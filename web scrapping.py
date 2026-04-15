import requests
from bs4 import BeautifulSoup
import json
import os

# Konfigurasi
FILE_NAME = 'data.json'
URL = "https://islamiyah.id/"

def ambil_data_web():
    """Melakukan scraping data dari islamiyah.id dengan ID bawaan Elemen."""
    print(f"\n🔍 Mencoba mengambil data dari: {URL}")
    
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
    }
    
    try:
        response = requests.get(URL, headers=headers, timeout=10)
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

                        id_final = f"{id_bawaan}_{index + 1}" if id_bawaan != 'N/A' else f"item_tanpa_id_{index + 1}"
                        
                        extracted_data.append({
                            "id": id_final, 
                            "judul": judul,
                            "info": "Tidak ada deskripsi pada list"
                        })
                    except Exception:
                        continue
                        
        return extracted_data
    except Exception as e:
        print(f"❌ Terjadi kesalahan saat scraping: {e}")
        return []

def simpan_ke_json(new_data):
    """Menyimpan data hasil scraping ke JSON dengan pengecekan duplikat."""
    if not new_data:
        print("❌ Tidak ada data yang ditarik.")
        return 

    existing_data = []
    if os.path.exists(FILE_NAME):
        try:
            with open(FILE_NAME, "r", encoding='utf-8') as f:
                existing_data = json.load(f)
        except json.JSONDecodeError:
            existing_data = []

    existing_titles = {item.get('judul') for item in existing_data if isinstance(item, dict)}
    
    count_added = 0
    for item in new_data:
        if item['judul'] not in existing_titles:
            existing_data.append(item)
            count_added += 1

    with open(FILE_NAME, 'w', encoding='utf-8') as f:
        json.dump(existing_data, f, indent=4, ensure_ascii=False)
    
    print(f"✅ Berhasil! Menambahkan {count_added} data baru ke {FILE_NAME}.")

if __name__ == "__main__":
    print("🚀 Memulai proses scraping islamiyah.id...")
    hasil_scrape = ambil_data_web()
    simpan_ke_json(hasil_scrape)