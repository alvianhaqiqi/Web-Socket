import asyncio
import json
import websockets
import os
from datetime import datetime

DATA_FILE = "data.json"

connected_clients = set()

def load_data():
    """Load data from JSON file"""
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

async def broadcast(data):
    """Broadcast to all connected clients"""
    if connected_clients:
        message = json.dumps(data)
        await asyncio.gather(*[client.send(message) for client in connected_clients], return_exceptions=True)

async def handle_crud(action, data):
    """Handle CRUD operations"""
    db = load_data()
    result = {"status": "success", "action": action}
    
    if action == "create":
        # Add new item
        new_item = {
            "id": f"MANUAL-{datetime.now().timestamp()}",
            "judul": data.get("judul"),
            "info": data.get("info", ""),
            "created_at": str(datetime.now())
        }
        db.append(new_item)
        save_data(db)
        result["item"] = new_item
        await broadcast({"type": "db_update", "action": "create", "item": new_item})
        
    elif action == "read":
        # Get all items
        result["data"] = db
        
    elif action == "update":
        # Update item by id
        item_id = data.get("id")
        for item in db:
            if item.get("id") == item_id:
                item["judul"] = data.get("judul", item["judul"])
                item["info"] = data.get("info", item["info"])
                item["updated_at"] = str(datetime.now())
                save_data(db)
                result["item"] = item
                await broadcast({"type": "db_update", "action": "update", "item": item})
                break
        else:
            result["status"] = "error"
            result["message"] = "ID not found"
            
    elif action == "delete":
        # Delete item by id
        item_id = data.get("id")
        new_db = [item for item in db if item.get("id") != item_id]
        if len(new_db) < len(db):
            save_data(new_db)
            result["deleted_id"] = item_id
            await broadcast({"type": "db_update", "action": "delete", "id": item_id})
        else:
            result["status"] = "error"
            result["message"] = "ID not found"
    
    return result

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
                    
                elif msg_type == "scrape_start":
                    await websocket.send(json.dumps({
                        "type": "scrape_status",
                        "status": "starting",
                        "message": "Scraping process started..."
                    }))
                    
                elif msg_type == "crud":
                    result = await handle_crud(request.get("action"), request.get("data", {}))
                    await websocket.send(json.dumps({
                        "type": "crud_response",
                        "result": result
                    }))
                    
                elif msg_type == "get_data":
                    db = load_data()
                    await websocket.send(json.dumps({
                        "type": "data_update",
                        "data": db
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

async def main():
    async with websockets.serve(handler, "localhost", 8765):
        print("="*60)
        print("🔌 WebSocket Server Running with CRUD Support")
        print("📍 ws://localhost:8765")
        print("📁 Data file: data.json")
        print("="*60)
        print("\nWaiting for connections...\n")
        await asyncio.Future()

if __name__ == "__main__":
    asyncio.run(main())