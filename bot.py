"""
3D Print Manager — a Discord queue bot for a shared 3D printer.
3D Print Manager —— 给共享 3D 打印机用的 Discord 排队机器人。

Architecture / 架构（三块拼起来）:
  1. Discord bot (discord.py): /print command -> modal form -> public queue
     card with Start/Complete buttons; completion pings the requester and
     archives the card. No database — queue state lives in the card message.
     Discord 机器人本体：/print 收文件 → 弹窗填参数 → 公开排队卡片带开始/
     完成按钮；完成自动 @ 提交人并归档。没有数据库，排队状态就写在卡片
     消息里，谁在等所有人一眼看清。
  2. Flask keep-alive page: a one-line web page so the hosting platform
     (Render free tier) sees web traffic and does not spin the instance down.
     Flask 保活页：Render 是给网站用的，只认"有没有网页被访问"；机器人
     本体连的是 Discord、没有网页可访问，所以塞一个一行字的网页专门
     给平台和监控看。
  3. UptimeRobot pings that page every 5 minutes to keep the free instance
     awake (14-minute interval / 30s timeout once left it "dead" for months:
     checks kept hitting a sleeping instance and timing out before it woke).
     UptimeRobot 每 5 分钟敲一次保活页，免费实例就不敢休眠。曾经设成
     14 分钟间隔、30 秒超时，结果检查总撞上休眠、等不及醒来就判失败，
     机器人"死了"好几个月——5 分钟 / 60 秒是修好后的配置。

Environment variables (names only; values live on the host, never in code):
环境变量（只写名字，值放在部署平台上，绝不写进代码，开源才安全）:
  DISCORD_TOKEN       bot token from the Discord Developer Portal
                      机器人的钥匙，在 Developer Portal 生成，只出现一次
  ARCHIVE_CHANNEL_ID  channel that receives completed cards (#print-history)
                      归档频道 ID，完成的卡片转发到那里
  PORT                web port assigned by the host (defaults to 8080)
                      平台分配的网页端口，本地跑时默认 8080
"""

import discord
from discord.ext import commands
from discord import app_commands
import os
from flask import Flask
from threading import Thread

# --- Discord bot core logic ---
# --- Discord 机器人核心逻辑 ---
# Only the message-content intent is requested: that is all this bot needs,
# so the other privileged intents stay off in the Developer Portal.
# 只请求 message_content 一个 Intent：这个机器人只用得到它，Developer
# Portal 里另外两个特权开关不用开，权限越小越安全。
intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents)

# 1. Button-based print status management panel
# 1. 按钮卡片：排队状态就存在这张卡片消息里，没有数据库
class PrintManageView(discord.ui.View):
    def __init__(self, requester: discord.Member):
        # timeout=None keeps the buttons clickable indefinitely instead of
        # expiring after the default few minutes.
        # timeout=None 让按钮永久可点，不会默认几分钟后过期失效。
        # Note: the requester is held in memory, so after a restart old cards
        # can no longer ping the right person — a known limitation.
        # 注意：提交人信息存在内存里，机器人重启后旧卡片点完成时 @ 的人
        # 可能不对，这是已知限制，写进 README 了。
        super().__init__(timeout=None)  # Keep the buttons available permanently
        self.requester = requester

    # custom_id is the button's stable identity: after a restart Discord
    # routes clicks back to this handler by custom_id, not by message.
    # custom_id 是按钮的固定编号：机器人重启后，Discord 靠这个编号把点击
    # 路由回这个处理函数，而不是靠消息本身。
    @discord.ui.button(label="Start Printing", style=discord.ButtonStyle.primary, custom_id="btn_start")
    async def start_print(self, interaction: discord.Interaction, button: discord.ui.Button):
        # Edit the same card in place: gold + "Printing", so the channel
        # always shows one card per job with its current state.
        # 原地改同一张卡片：变金色、状态改"正在打印"，频道里一个任务
        # 永远只有一张卡，状态一目了然。
        embed = interaction.message.embeds[0]
        embed.color = discord.Color.gold()
        embed.set_field_at(1, name="Status", value="Printing 🖨️", inline=False)
        await interaction.response.edit_message(embed=embed)

    @discord.ui.button(label="Printing Complete", style=discord.ButtonStyle.success, custom_id="btn_finish")
    async def finish_print(self, interaction: discord.Interaction, button: discord.ui.Button):
        # 1. Notify the requester
        # 1. 先 @ 提交人来取件，不然打完了没人知道
        await interaction.channel.send(f"📢 Notification: {self.requester.mention}, your model has finished printing. Please collect it soon!")

        # 2. Update the card to its final status
        # 2. 卡片改成最终状态（绿色），这张就是要归档的那张
        embed = interaction.message.embeds[0]
        embed.color = discord.Color.green()
        embed.set_field_at(1, name="Status", value="✅ Completed and Archived", inline=False)

        # 3. Move the card to the archive channel using the channel ID from the environment
        # 3. 把卡片转发到归档频道；频道 ID 读环境变量，不写死在代码里，
        #    别人复现时填自己服务器的频道就行
        archive_id = int(os.environ.get("ARCHIVE_CHANNEL_ID", 0))
        archive_channel = bot.get_channel(archive_id)
        if archive_channel:
            await archive_channel.send(embed=embed)
        else:
            await interaction.channel.send("⚠️ Warning: Archive channel not found. The task was marked complete but could not be moved.")

        # 4. Delete the task card from the original channel
        # 4. 删掉原频道的卡片，队列里只留还没打完的，不刷屏
        await interaction.message.delete()

# 2. Required parameter modal
# 2. 弹窗表单：/print 传完文件后弹出，收集材料和数量
class PrintRequestModal(discord.ui.Modal):
    def __init__(self, file_attachment: discord.Attachment):
        super().__init__(title="Additional Print Parameters")
        self.file_attachment = file_attachment

        # Define the text input fields
        # 两个输入框都必填：材料决定用哪卷料，数量决定打几个
        self.material = discord.ui.TextInput(label="Material (e.g. PLA/PETG/ABS)", placeholder="Enter the material...", required=True)
        self.quantity = discord.ui.TextInput(label="Print Quantity", placeholder="1", required=True)

        # Add the input fields to the modal
        # 把输入框挂到弹窗上，不挂就不会显示
        self.add_item(self.material)
        self.add_item(self.quantity)

    async def on_submit(self, interaction: discord.Interaction):
        # Generate the task board card
        # 生成排队卡片：文件只存链接不下载，点文件名就能取；
        # 注意链接是 Discord 签名链接会过期，看到卡片应先把文件下下来
        embed = discord.Embed(title="📋 New Print Task", color=discord.Color.blue())
        embed.add_field(name="Model File", value=f"[{self.file_attachment.filename}]({self.file_attachment.url})", inline=False)
        embed.add_field(name="Status", value="Waiting ⏳", inline=False)
        embed.add_field(name="Material", value=self.material.value, inline=True)
        embed.add_field(name="Quantity", value=self.quantity.value, inline=True)
        embed.set_footer(text=f"Submitted by: {interaction.user.display_name}")

        # Attach the buttons and post the card publicly — the card IS the queue.
        # 挂上按钮发到频道：这张公开卡片就是队列本身，不用另外维护名单
        view = PrintManageView(interaction.user)
        await interaction.response.send_message(embed=embed, view=view)

# 3. Slash command with a required attachment
# 3. 斜杠命令：必须带一个模型文件附件，不带发不出来
@bot.tree.command(name="print", description="Upload a model file and submit a print request")
@app_commands.describe(file="Upload the model file you want to print (required)")
async def slash_print(interaction: discord.Interaction, file: discord.Attachment):
    # Open the form directly and collect the material and quantity
    # 直接弹出表单收材料和数量，文件先攥在手里，提交时一起写进卡片
    await interaction.response.send_modal(PrintRequestModal(file))

@bot.event
async def on_ready():
    # Sync registers /print with Discord so it shows up in autocomplete;
    # without this the command exists in code but users cannot see it.
    # sync 把 /print 注册到 Discord，输入框打 / 时才看得到；
    # 不同步的话命令只存在于代码里，用户根本调不出来。
    await bot.tree.sync()
    print(f"🤖 Bot is online: {bot.user}")

# --- Lightweight web service for cloud platform health checks and UptimeRobot ---
# --- 保活网页：给云平台存活检查和 UptimeRobot 敲门用的 ---
# Render's free tier spins down after ~15 minutes without web traffic, which
# would take the bot offline. This one-line page exists purely so that
# UptimeRobot's 5-minute ping counts as traffic and the instance stays awake.
# Render 免费实例约 15 分钟没网页访问就休眠，机器人随之离线。这个一行字
# 的网页纯粹是给 UptimeRobot 每 5 分钟敲一次、让平台觉得"有人访问"用的。
app = Flask(__name__)
@app.route('/')
def home():
    return "3D Print Bot is running smoothly!"

def run_flask():
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))

# --- Application entry point ---
# --- 启动器：一个进程干两件事 ---
if __name__ == "__main__":
    # Flask runs in a side thread; the bot owns the main thread.
    # Flask 放子线程跑，机器人占主线程，互不阻塞。
    Thread(target=run_flask).start()
    # Token comes from the environment, never from source code.
    # token 从环境变量读，绝不写死在代码里——写死了开源等于把钥匙送人。
    bot.run(os.environ.get("DISCORD_TOKEN"))
