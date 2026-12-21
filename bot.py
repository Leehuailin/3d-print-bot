import discord
from discord.ext import commands
from discord import app_commands
import os
from flask import Flask
from threading import Thread

# --- Discord bot core logic ---
intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents)

# 1. Button-based print status management panel
class PrintManageView(discord.ui.View):
    def __init__(self, requester: discord.Member):
        super().__init__(timeout=None)  # Keep the buttons available permanently
        self.requester = requester

    @discord.ui.button(label="Start Printing", style=discord.ButtonStyle.primary, custom_id="btn_start")
    async def start_print(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = interaction.message.embeds[0]
        embed.color = discord.Color.gold()
        embed.set_field_at(1, name="Status", value="Printing 🖨️", inline=False)
        await interaction.response.edit_message(embed=embed)

    @discord.ui.button(label="Printing Complete", style=discord.ButtonStyle.success, custom_id="btn_finish")
    async def finish_print(self, interaction: discord.Interaction, button: discord.ui.Button):
        # 1. Notify the requester
        await interaction.channel.send(f"📢 Notification: {self.requester.mention}, your model has finished printing. Please collect it soon!")

        # 2. Update the card to its final status
        embed = interaction.message.embeds[0]
        embed.color = discord.Color.green()
        embed.set_field_at(1, name="Status", value="✅ Completed and Archived", inline=False)

        # 3. Move the card to the archive channel using the channel ID from the environment
        archive_id = int(os.environ.get("ARCHIVE_CHANNEL_ID", 0))
        archive_channel = bot.get_channel(archive_id)
        if archive_channel:
            await archive_channel.send(embed=embed)
        else:
            await interaction.channel.send("⚠️ Warning: Archive channel not found. The task was marked complete but could not be moved.")

        # 4. Delete the task card from the original channel
        await interaction.message.delete()

# 2. Required parameter modal
class PrintRequestModal(discord.ui.Modal):
    def __init__(self, file_attachment: discord.Attachment):
        super().__init__(title="Additional Print Parameters")
        self.file_attachment = file_attachment

        # Define the text input fields
        self.material = discord.ui.TextInput(label="Material (e.g. PLA/PETG/ABS)", placeholder="Enter the material...", required=True)
        self.quantity = discord.ui.TextInput(label="Print Quantity", placeholder="1", required=True)

        # Add the input fields to the modal
        self.add_item(self.material)
        self.add_item(self.quantity)

    async def on_submit(self, interaction: discord.Interaction):
        # Generate the task board card
        embed = discord.Embed(title="📋 New Print Task", color=discord.Color.blue())
        embed.add_field(name="Model File", value=f"[{self.file_attachment.filename}]({self.file_attachment.url})", inline=False)
        embed.add_field(name="Status", value="Waiting ⏳", inline=False)
        embed.add_field(name="Material", value=self.material.value, inline=True)
        embed.add_field(name="Quantity", value=self.quantity.value, inline=True)
        embed.set_footer(text=f"Submitted by: {interaction.user.display_name}")

        view = PrintManageView(interaction.user)
        await interaction.response.send_message(embed=embed, view=view)

# 3. Slash command with a required attachment
@bot.tree.command(name="print", description="Upload a model file and submit a print request")
@app_commands.describe(file="Upload the model file you want to print (required)")
async def slash_print(interaction: discord.Interaction, file: discord.Attachment):
    # Open the form directly and collect the material and quantity
    await interaction.response.send_modal(PrintRequestModal(file))

@bot.event
async def on_ready():
    await bot.tree.sync()
    print(f"🤖 Bot is online: {bot.user}")

# --- Lightweight web service for cloud platform health checks and UptimeRobot ---
app = Flask(__name__)
@app.route('/')
def home():
    return "3D Print Bot is running smoothly!"

def run_flask():
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))

# --- Application entry point ---
if __name__ == "__main__":
    Thread(target=run_flask).start()
    bot.run(os.environ.get("DISCORD_TOKEN"))
