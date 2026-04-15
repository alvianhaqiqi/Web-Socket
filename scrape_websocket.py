import requests
from bs4 import BeautifulSoup
import json
import os
import asyncio
import websockets
from datetime import datetime

DATA_FILE = "data.json"
WS_URL = "ws://localhost:8765"

def load_existing_data():
    """Load existing data from JSON file"""
    if not os.path.exists(DATA_FILE):
        return []
    try:
        with open(DATA_FILE, "r", encoding='utf-8') as f:
            return json.load(f)
    except:
        return []

def save_data(data):
    """Save data to JSON file"""
    with open(DATA_FILE, "w", encoding='utf-8') as f:
        json.dump(data, f, indent=4, ensure_ascii=False)

async def send_via_websocket(websocket, data):
    """Send data via WebSocket"""
    if websocket:
        try:
            await websocket.send(json.dumps({
                "type": "scrape_result",
                "data": data,
                "timestamp": str(datetime.now())
            }))
        except:
            pass

async def scrape_islamiyah(websocket=None):
    """Scrape data from islamiyah.id"""
    URL = "https://islamiyah.id/"
    
    print(f"\n🔍 Scraping from: {URL}")
    
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
    }
    
    try:
        response = requests.get(URL, headers=headers, timeout=10)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, 'html.parser')
        
        # Find all div with wb_text_element class
        container_divs = soup.find_all('div', class_='wb_text_element')
        
        extracted_data = []
        for div in container_divs:
            id_bawaan = div.get('id', 'N/A')
            ol_element = div.find('ol')
            
            if ol_element:
                list_items = ol_element.find_all('li')
                
                for index, li in enumerate(list_items):
                    try:
                        link_element = li.find('a', href=True)
                        
                        if link_element:
                            judul = link_element.text.strip()
                        else:
                            judul = li.text.strip()
                            
                        if not judul:
                            continue
                        
                        # Extract amount/nominal from title
                        nominal = ""
                        if "(" in judul and ")" in judul:
                            nominal = judul.split("(")[-1].split(")")[0]
                        
                        id_final = f"{id_bawaan}_{index + 1}" if id_bawaan != 'N/A' else f"item_tanpa_id_{index + 1}"
                        
                        item_data = {
                            "id": id_final,
                            "judul": judul,
                            "info": "Tidak ada deskripsi pada list",
                            "nominal": nominal,
                            "source": "scraping",
                            "scraped_at": str(datetime.now())
                        }
                        
                        extracted_data.append(item_data)
                        print(f"  ✓ Found: {judul[:50]}...")
                        
                        # Send via WebSocket immediately
                        if websocket:
                            await send_via_websocket(websocket, item_data)
                            
                    except Exception as e:
                        print(f"  ✗ Error: {e}")
                        continue
        
        return extracted_data
        
    except Exception as e:
        print(f"❌ Scraping error: {e}")
        return []

async def merge_to_json(new_data):
    """Merge scraped data to existing JSON without duplicates"""
    if not new_data:
        print("❌ No data to merge")
        return 0
    
    existing_data = load_existing_data()
    existing_titles = {item.get('judul') for item in existing_data if isinstance(item, dict)}
    
    count_added = 0
    for item in new_data:
        if item['judul'] not in existing_titles:
            existing_data.append(item)
            count_added += 1
    
    save_data(existing_data)
    return count_added

async def scrape_and_send():
    """Main function to scrape and send via WebSocket"""
    print("\n" + "="*60)
    print("🚀 WEB SCRAPING WITH WEBSOCKET")
    print("="*60)
    
    # Connect to WebSocket
    try:
        async with websockets.connect(WS_URL) as websocket:
            print("✅ Connected to WebSocket server")
            
            # Send start notification
            await websocket.send(json.dumps({
                "type": "scrape_start",
                "message": "Starting scraping process...",
                "timestamp": str(datetime.now())
            }))
            
            # Scrape data
            scraped_data = await scrape_islamiyah(websocket)
            
            if scraped_data:
                # Merge to JSON
                count_added = await merge_to_json(scraped_data)
                
                # Send completion notification
                await websocket.send(json.dumps({
                    "type": "scrape_complete",
                    "message": f"Scraping completed! Added {count_added} new items",
                    "total_scraped": len(scraped_data),
                    "new_items": count_added,
                    "timestamp": str(datetime.now())
                }))
                
                print(f"\n✅ Scraping completed!")
                print(f"   📊 Total scraped: {len(scraped_data)} items")
                print(f"   ✨ New items added: {count_added}")
                
                # Request updated data
                await websocket.send(json.dumps({"type": "get_data"}))
            else:
                print("❌ No data scraped")
                
    except Exception as e:
        print(f"❌ WebSocket connection failed: {e}")
        print("📝 Running in offline mode...")
        
        # Fallback: just scrape and save locally
        scraped_data = await scrape_islamiyah()
        if scraped_data:
            count_added = await merge_to_json(scraped_data)
            print(f"\n✅ Saved {count_added} new items to {DATA_FILE}")

async def main():
    await scrape_and_send()

if __name__ == "__main__":
    asyncio.run(main())