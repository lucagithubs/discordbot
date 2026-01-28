import discord
from discord.ext import commands
from discord import app_commands
import aiohttp
import asyncio
from typing import Optional, Literal
from datetime import datetime

# Initialize bot with intents
intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix='!', intents=intents)

# Cache for bazaar data
bazaar_cache = {
    'data': None,
    'timestamp': None,
    'cache_duration': 60  # Cache for 60 seconds
}

def short_number(n):
    """Format numbers in short form (k, m, b)"""
    if n >= 1e9:
        return f"{n/1e9:.1f}b"
    elif n >= 1e6:
        return f"{n/1e6:.1f}m"
    elif n >= 1e3:
        return f"{n/1e3:.1f}k"
    return str(int(n))

async def fetch_bazaar_data():
    """Fetch bazaar data with caching"""
    now = datetime.now()
    
    # Check cache
    if (bazaar_cache['data'] and bazaar_cache['timestamp'] and 
        (now - bazaar_cache['timestamp']).seconds < bazaar_cache['cache_duration']):
        return bazaar_cache['data']
    
    # Fetch new data
    async with aiohttp.ClientSession() as session:
        async with session.get('https://api.hypixel.net/v2/skyblock/bazaar') as resp:
            if resp.status == 200:
                data = await resp.json()
                bazaar_cache['data'] = data.get('products', {})
                bazaar_cache['timestamp'] = now
                return bazaar_cache['data']
    return None

def calculate_flips(bzdata, max_budget=100_000_000, min_profit=50_000, hide_enchants=True, sort_by='profit'):
    """Calculate profitable flips from bazaar data"""
    flips = []
    
    for item_id, item_data in bzdata.items():
        # Skip enchantments if hiding
        if hide_enchants and item_id.startswith('ENCHANTMENT_'):
            continue
        
        quick_status = item_data.get('quick_status')
        if not quick_status:
            continue
        
        buy_price = quick_status.get('sellPrice', 0)  # Price to buy from bazaar
        sell_price = quick_status.get('buyPrice', 0)  # Price to sell to bazaar
        
        if buy_price > max_budget or buy_price == 0:
            continue
        
        # Calculate profit after 1.25% tax
        profit = sell_price - buy_price - (sell_price * 0.0125)
        
        if profit < min_profit:
            continue
        
        margin = (profit / buy_price) * 100 if buy_price > 0 else 0
        
        flips.append({
            'id': item_id,
            'name': item_id.replace('_', ' ').title(),
            'buy': buy_price,
            'sell': sell_price,
            'profit': profit,
            'margin': margin
        })
    
    # Sort based on criteria
    if sort_by == 'profit':
        flips.sort(key=lambda x: x['profit'], reverse=True)
    elif sort_by == 'margin':
        flips.sort(key=lambda x: x['margin'], reverse=True)
    elif sort_by == 'buy':
        flips.sort(key=lambda x: x['buy'])
    
    return flips

class FlipPaginator(discord.ui.View):
    """Paginator for flip listings"""
    
    def __init__(self, flips, items_per_page=25, sort_by='profit'):
        super().__init__(timeout=300)  # 5 minute timeout
        self.flips = flips
        self.items_per_page = items_per_page
        self.current_page = 0
        self.sort_by = sort_by
        self.max_pages = max(1, (len(flips) - 1) // items_per_page + 1)
        
        # Update button states
        self.update_buttons()
    
    def update_buttons(self):
        """Enable/disable buttons based on current page"""
        self.previous_button.disabled = self.current_page == 0
        self.next_button.disabled = self.current_page >= self.max_pages - 1
        self.first_button.disabled = self.current_page == 0
        self.last_button.disabled = self.current_page >= self.max_pages - 1
    
    def create_embed(self):
        """Create embed for current page"""
        start_idx = self.current_page * self.items_per_page
        end_idx = min(start_idx + self.items_per_page, len(self.flips))
        page_flips = self.flips[start_idx:end_idx]
        
        # Create embed
        embed = discord.Embed(
            title="⚔️ Hypixel SkyBlock Bazaar Flips",
            description=f"Top flips sorted by **{self.sort_by.title()}**",
            color=0x6366F1,
            timestamp=datetime.now()
        )
        
        # Add flips as fields
        for i, flip in enumerate(page_flips, start=start_idx + 1):
            # Top 15% get a special emoji
            is_top = i <= len(self.flips) * 0.15
            emoji = "💎" if is_top else "📊"
            
            field_name = f"{emoji} #{i} - {flip['name']}"
            field_value = (
                f"**Buy:** {short_number(flip['buy'])} | "
                f"**Sell:** {short_number(flip['sell'])}\n"
                f"**Profit:** {short_number(flip['profit'])} | "
                f"**Margin:** {flip['margin']:.1f}%"
            )
            embed.add_field(name=field_name, value=field_value, inline=False)
        
        # Footer with page info
        embed.set_footer(text=f"Page {self.current_page + 1}/{self.max_pages} • {len(self.flips)} total flips")
        
        return embed
    
    @discord.ui.button(label="⏮️ First", style=discord.ButtonStyle.secondary)
    async def first_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.current_page = 0
        self.update_buttons()
        await interaction.response.edit_message(embed=self.create_embed(), view=self)
    
    @discord.ui.button(label="◀️ Previous", style=discord.ButtonStyle.primary)
    async def previous_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.current_page = max(0, self.current_page - 1)
        self.update_buttons()
        await interaction.response.edit_message(embed=self.create_embed(), view=self)
    
    @discord.ui.button(label="Next ▶️", style=discord.ButtonStyle.primary)
    async def next_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.current_page = min(self.max_pages - 1, self.current_page + 1)
        self.update_buttons()
        await interaction.response.edit_message(embed=self.create_embed(), view=self)
    
    @discord.ui.button(label="Last ⏭️", style=discord.ButtonStyle.secondary)
    async def last_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.current_page = self.max_pages - 1
        self.update_buttons()
        await interaction.response.edit_message(embed=self.create_embed(), view=self)
    
    @discord.ui.button(label="🔄 Refresh", style=discord.ButtonStyle.success)
    async def refresh_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()
        # Clear cache to force refresh
        bazaar_cache['data'] = None
        await interaction.followup.send("♻️ Data refreshed!", ephemeral=True)

@bot.event
async def on_ready():
    print(f'{bot.user} is ready and online!')
    try:
        synced = await bot.tree.sync()
        print(f"Synced {len(synced)} command(s)")
    except Exception as e:
        print(f"Failed to sync commands: {e}")

@bot.tree.command(name="flips", description="Show top Bazaar flips")
@app_commands.describe(
    max_budget="Maximum budget (e.g., 100m, 50k)",
    min_profit="Minimum profit required (e.g., 50k, 1m)",
    sort_by="Sort flips by",
    hide_enchants="Hide enchantment books"
)
async def flips(
    interaction: discord.Interaction,
    max_budget: Optional[str] = "100m",
    min_profit: Optional[str] = "50k",
    sort_by: Optional[Literal["profit", "margin", "buy"]] = "profit",
    hide_enchants: Optional[bool] = True
):
    """Show bazaar flips with pagination"""
    await interaction.response.defer()
    
    # Parse budget values
    def parse_value(v):
        if not v:
            return 0
        v = v.lower()
        num = float(''.join(c for c in v if c.isdigit() or c == '.'))
        if 'b' in v:
            return num * 1e9
        elif 'm' in v:
            return num * 1e6
        elif 'k' in v:
            return num * 1e3
        return num
    
    max_budget_val = parse_value(max_budget)
    min_profit_val = parse_value(min_profit)
    
    # Fetch bazaar data
    bzdata = await fetch_bazaar_data()
    
    if not bzdata:
        await interaction.followup.send("❌ Failed to fetch bazaar data. Please try again later.")
        return
    
    # Calculate flips
    flips = calculate_flips(bzdata, max_budget_val, min_profit_val, hide_enchants, sort_by)
    
    if not flips:
        await interaction.followup.send(
            f"❌ No flips found with budget {max_budget} and min profit {min_profit}"
        )
        return
    
    # Create paginator view
    view = FlipPaginator(flips, sort_by=sort_by)
    embed = view.create_embed()
    
    await interaction.followup.send(embed=embed, view=view)

@bot.tree.command(name="clearflips", description="Clear bazaar data cache")
async def clearflips(interaction: discord.Interaction):
    """Clear the bazaar cache"""
    bazaar_cache['data'] = None
    bazaar_cache['timestamp'] = None
    await interaction.response.send_message("✅ Cache cleared!", ephemeral=True)

# Run the bot
if __name__ == "__main__":
    import os
    from pathlib import Path
    
    # Try to load from .env file if it exists
    env_file = Path('.env')
    if env_file.exists():
        try:
            from dotenv import load_dotenv
            load_dotenv()
            print("✅ Loaded environment variables from .env file")
        except ImportError:
            print("⚠️  python-dotenv not installed, using system environment variables")
    
    TOKEN = os.getenv('DISCORD_BOT_TOKEN')
    
    if not TOKEN:
        print("❌ Error: DISCORD_BOT_TOKEN environment variable not set!")
        print("\n📋 To run this bot:")
        print("1. Create a bot at https://discord.com/developers/applications")
        print("2. Enable 'Message Content Intent' in Bot settings")
        print("3. Set the token:")
        print("   • Create a .env file with: DISCORD_BOT_TOKEN=your_token")
        print("   • OR set environment variable: export DISCORD_BOT_TOKEN='your_token'")
        print("4. Run: python discord_bot.py")
        print("\n📚 See RAILWAY_SETUP.md for complete deployment guide")
        exit(1)
    else:
        print("🚀 Starting bot...")
        try:
            bot.run(TOKEN)
        except discord.errors.LoginFailure:
            print("❌ Invalid bot token! Please check your DISCORD_BOT_TOKEN")
            exit(1)
        except Exception as e:
            print(f"❌ Error starting bot: {e}")
            exit(1)
