import json
import os
import asyncio
import websockets
import requests
from bs4 import BeautifulSoup
from datetime import datetime
import threading
import time

# ==================== KONFIGURASI ====================
DATA_FILE = "data.json"
WS_URL = "ws://localhost:8765"
SCRAPE_URL = "https://islamiyah.id/"

connected_clients = set()
scraping_in_progress = False

# ==================== FUNGSI CRUD ====================

def load_data():
    """Load data from JSON file"""
    if not os.path.exists(DATA_FILE):
        return []
    try:
        with open(DATA_FILE, "r", encoding='utf-8') as f:
            return json.load(f)
    except (json.JSONDecodeError, FileNotFoundError):
        return []

def save_data(data):
    """Save data to JSON file"""
    with open(DATA_FILE, "w", encoding='utf-8') as f:
        json.dump(data, f, indent=4, ensure_ascii=False)

def tambah_item(judul, info="Tidak ada deskripsi"):
    """Tambah item baru (CREATE)"""
    data = load_data()
    new_id = f"MANUAL-{int(time.time())}"
    new_item = {
        "id": new_id,
        "judul": judul,
        "info": info,
        "source": "manual",
        "created_at": str(datetime.now())
    }
    data.append(new_item)
    save_data(data)
    return new_item

def lihat_semua():
    """Lihat semua data (READ)"""
    return load_data()

def update_item(item_id, judul_baru, info_baru):
    """Update item (UPDATE)"""
    data = load_data()
    for item in data:
        if item.get("id") == item_id:
            item["judul"] = judul_baru
            item["info"] = info_baru
            item["updated_at"] = str(datetime.now())
            save_data(data)
            return item
    return None

def hapus_item(item_id):
    """Hapus item (DELETE)"""
    data = load_data()
    new_data = [item for item in data if item.get("id") != item_id]
    if len(new_data) < len(data):
        save_data(new_data)
        return True
    return False

def get_statistik():
    """Get statistics"""
    data = load_data()
    total = len(data)
    scraping_count = len([d for d in data if d.get('source') == 'scraping'])
    manual_count = total - scraping_count
    return {
        "total": total,
        "scraping": scraping_count,
        "manual": manual_count
    }

# ==================== FUNGSI SCRAPING ====================

def scrape_islamiyah():
    """Scrape data from islamiyah.id"""
    print(f"\n🔍 Scraping from: {SCRAPE_URL}")
    
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
    }
    
    try:
        response = requests.get(SCRAPE_URL, headers=headers, timeout=10)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, 'html.parser')
        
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
                        
                        # Extract nominal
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
                        
                    except Exception as e:
                        print(f"  ✗ Error: {e}")
                        continue
        
        return extracted_data
        
    except Exception as e:
        print(f"❌ Scraping error: {e}")
        return []

def merge_scraped_data(new_data):
    """Merge scraped data without duplicates"""
    if not new_data:
        return 0
    
    existing_data = load_data()
    existing_titles = {item.get('judul') for item in existing_data if isinstance(item, dict)}
    
    count_added = 0
    for item in new_data:
        if item['judul'] not in existing_titles:
            existing_data.append(item)
            count_added += 1
    
    save_data(existing_data)
    return count_added

async def run_scraping_and_broadcast():
    """Run scraping and broadcast results to all clients"""
    global scraping_in_progress
    
    if scraping_in_progress:
        return {"status": "error", "message": "Scraping already in progress"}
    
    scraping_in_progress = True
    
    try:
        # Send start notification
        await broadcast({
            "type": "scrape_status",
            "status": "start",
            "message": "Scraping started...",
            "timestamp": str(datetime.now())
        })
        
        # Perform scraping
        scraped_data = scrape_islamiyah()
        
        if scraped_data:
            # Merge to database
            count_added = merge_scraped_data(scraped_data)
            
            # Broadcast each new item
            for item in scraped_data:
                existing_titles = {d.get('judul') for d in load_data()}
                if item['judul'] in existing_titles:
                    await broadcast({
                        "type": "scrape_result",
                        "data": item,
                        "timestamp": str(datetime.now())
                    })
            
            # Send completion notification
            result = {
                "type": "scrape_complete",
                "status": "complete",
                "message": f"Scraping completed! Added {count_added} new items",
                "total_scraped": len(scraped_data),
                "new_items": count_added,
                "timestamp": str(datetime.now())
            }
            await broadcast(result)
            
            # Broadcast updated stats
            await broadcast({
                "type": "stats_update",
                "stats": get_statistik(),
                "timestamp": str(datetime.now())
            })
            
            return {"status": "success", "added": count_added, "total": len(scraped_data)}
        else:
            await broadcast({
                "type": "scrape_status",
                "status": "error",
                "message": "No data scraped",
                "timestamp": str(datetime.now())
            })
            return {"status": "error", "message": "No data scraped"}
            
    finally:
        scraping_in_progress = False

# ==================== WEBSOCKET HANDLER ====================

async def broadcast(data):
    """Broadcast to all connected clients"""
    if connected_clients:
        message = json.dumps(data)
        await asyncio.gather(*[client.send(message) for client in connected_clients], return_exceptions=True)

async def handle_crud_websocket(action, data):
    """Handle CRUD operations via WebSocket"""
    
    if action == "create":
        judul = data.get("judul", "")
        info = data.get("info", "Tidak ada deskripsi")
        if judul:
            new_item = tambah_item(judul, info)
            await broadcast({
                "type": "db_update",
                "action": "create",
                "item": new_item,
                "timestamp": str(datetime.now())
            })
            await broadcast({
                "type": "stats_update",
                "stats": get_statistik()
            })
            return {"status": "success", "item": new_item}
        return {"status": "error", "message": "Judul required"}
    
    elif action == "read":
        data = lihat_semua()
        return {"status": "success", "data": data}
    
    elif action == "update":
        item_id = data.get("id")
        judul = data.get("judul")
        info = data.get("info")
        updated = update_item(item_id, judul, info)
        if updated:
            await broadcast({
                "type": "db_update",
                "action": "update",
                "item": updated,
                "timestamp": str(datetime.now())
            })
            await broadcast({
                "type": "stats_update",
                "stats": get_statistik()
            })
            return {"status": "success", "item": updated}
        return {"status": "error", "message": "ID not found"}
    
    elif action == "delete":
        item_id = data.get("id")
        deleted = hapus_item(item_id)
        if deleted:
            await broadcast({
                "type": "db_update",
                "action": "delete",
                "id": item_id,
                "timestamp": str(datetime.now())
            })
            await broadcast({
                "type": "stats_update",
                "stats": get_statistik()
            })
            return {"status": "success", "deleted_id": item_id}
        return {"status": "error", "message": "ID not found"}
    
    elif action == "stats":
        return {"status": "success", "stats": get_statistik()}
    
    return {"status": "error", "message": "Unknown action"}

async def handler(websocket):
    """Handle WebSocket connection"""
    connected_clients.add(websocket)
    print(f"✅ Client connected. Total: {len(connected_clients)}")
    
    try:
        # Send initial data
        db = load_data()
        await websocket.send(json.dumps({
            "type": "init",
            "data": db,
            "stats": get_statistik(),
            "timestamp": str(datetime.now())
        }))
        
        async for message in websocket:
            try:
                request = json.loads(message)
                msg_type = request.get("type")
                
                if msg_type == "ping":
                    await websocket.send(json.dumps({
                        "type": "pong",
                        "timestamp": str(datetime.now())
                    }))
                    
                elif msg_type == "scrape":
                    # Run scraping in background
                    asyncio.create_task(run_scraping_and_broadcast())
                    await websocket.send(json.dumps({
                        "type": "scrape_triggered",
                        "message": "Scraping started in background",
                        "timestamp": str(datetime.now())
                    }))
                    
                elif msg_type == "crud":
                    result = await handle_crud_websocket(
                        request.get("action"), 
                        request.get("data", {})
                    )
                    await websocket.send(json.dumps({
                        "type": "crud_response",
                        "result": result
                    }))
                    
                elif msg_type == "get_data":
                    db = load_data()
                    await websocket.send(json.dumps({
                        "type": "data_update",
                        "data": db,
                        "stats": get_statistik()
                    }))
                    
            except json.JSONDecodeError:
                print(f"Invalid JSON: {message}")
            except Exception as e:
                print(f"Error handling message: {e}")
                
    except websockets.exceptions.ConnectionClosed:
        print("Client disconnected")
    finally:
        connected_clients.remove(websocket)
        print(f"❌ Client disconnected. Total: {len(connected_clients)}")

# ==================== MENU CRUD (CONSOLE) ====================

def menu_console():
    """Console menu for CRUD operations"""
    while True:
        print("\n" + "="*50)
        print("📚 MENU CRUD - MANAJEMEN DATA")
        print("="*50)
        print("1. Tambah data manual")
        print("2. Lihat semua data")
        print("3. Update data")
        print("4. Hapus data")
        print("5. Lihat statistik")
        print("6. Jalankan scraping")
        print("7. Keluar")
        
        pilih = input("\nPilihan (1-7): ").strip()
        
        if pilih == "1":
            judul = input("Judul: ")
            info = input("Info/Deskripsi: ")
            item = tambah_item(judul, info)
            print(f"✅ Item '{judul}' berhasil ditambahkan!")
            print(f"   ID: {item['id']}")
            
        elif pilih == "2":
            data = lihat_semua()
            if not data:
                print("📭 Tidak ada data")
            else:
                print("\n--- DAFTAR DATA ---")
                for idx, item in enumerate(data, 1):
                    print(f"\n{idx}. ID: {item.get('id', 'N/A')}")
                    print(f"   Judul: {item.get('judul', '-')}")
                    print(f"   Info: {item.get('info', '-')}")
                    print(f"   Source: {item.get('source', 'unknown')}")
                    
        elif pilih == "3":
            item_id = input("ID yang akan diupdate: ")
            judul = input("Judul baru: ")
            info = input("Info baru: ")
            updated = update_item(item_id, judul, info)
            if updated:
                print(f"✅ Data berhasil diupdate!")
            else:
                print("❌ ID tidak ditemukan")
                
        elif pilih == "4":
            item_id = input("ID yang akan dihapus: ")
            deleted = hapus_item(item_id)
            if deleted:
                print(f"✅ Data berhasil dihapus!")
            else:
                print("❌ ID tidak ditemukan")
                
        elif pilih == "5":
            stats = get_statistik()
            print("\n📊 STATISTIK")
            print(f"   Total data: {stats['total']}")
            print(f"   Data scraping: {stats['scraping']}")
            print(f"   Data manual: {stats['manual']}")
            
        elif pilih == "6":
            print("\n🚀 Menjalankan scraping...")
            result = asyncio.run(run_scraping_and_broadcast())
            if result.get('status') == 'success':
                print(f"✅ Scraping selesai! Added {result.get('added', 0)} items")
            else:
                print(f"❌ {result.get('message', 'Scraping failed')}")
                
        elif pilih == "7":
            print("👋 Keluar...")
            break
        else:
            print("⚠️ Pilihan tidak valid")

# ==================== WEBSOCKET SERVER ====================

async def run_websocket_server():
    """Run WebSocket server"""
    async with websockets.serve(handler, "localhost", 8765):
        print("="*60)
        print("🔌 WebSocket Server Running with CRUD + Scraping")
        print("📍 ws://localhost:8765")
        print("📁 Data file: data.json")
        print("="*60)
        print("\n🌐 Open client.html in browser for real-time dashboard")
        print("💻 Run menu CRUD in console")
        print("="*60)
        await asyncio.Future()

# ==================== MAIN ====================

def main():
    """Main function - run both WebSocket server and console menu"""
    
    # Start WebSocket server in background thread
    def run_server():
        asyncio.run(run_websocket_server())
    
    server_thread = threading.Thread(target=run_server, daemon=True)
    server_thread.start()
    
    # Wait a bit for server to start
    time.sleep(2)
    
    # Run console menu
    menu_console()

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n👋 Program stopped by user")
    except Exception as e:
        print(f"\n❌ Error: {e}")