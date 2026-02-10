from flask import Flask, request, jsonify, render_template, redirect, url_for
from flask_cors import CORS
import requests
from datetime import datetime, date
import sqlite3
import os

app = Flask(__name__)
CORS(app)

# RapidAPI Key
RAPIDAPI_KEY = 'db401c1b6bmsh972c950e3083436p1b2c1fjsn641ac13745ef'
RAPIDAPI_HOST = 'real-time-amazon-data.p.rapidapi.com'

# Datenbank initialisieren
DATABASE = 'loyalty.db'

def get_db():
    """Hole Datenbankverbindung"""
    db = sqlite3.connect(DATABASE)
    db.row_factory = sqlite3.Row
    return db

def init_db():
    """Erstelle Datenbank-Tabellen"""
    db = get_db()
    
    # Loyalty Programs
    db.execute('''
        CREATE TABLE IF NOT EXISTS loyalty_programs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            point_value REAL NOT NULL,
            logo_url TEXT,
            description TEXT,
            active BOOLEAN DEFAULT 1
        )
    ''')
    
    # Shop Loyalty Mappings
    db.execute('''
        CREATE TABLE IF NOT EXISTS shop_loyalty (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            shop_name TEXT NOT NULL,
            loyalty_program_id INTEGER NOT NULL,
            points_per_euro REAL NOT NULL,
            valid_from DATE,
            valid_until DATE,
            conditions TEXT,
            active BOOLEAN DEFAULT 1,
            FOREIGN KEY (loyalty_program_id) REFERENCES loyalty_programs(id)
        )
    ''')
    
    # Coupons
    db.execute('''
        CREATE TABLE IF NOT EXISTS coupons (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            shop_name TEXT NOT NULL,
            code TEXT,
            discount_type TEXT,
            discount_value REAL,
            min_purchase REAL,
            valid_from DATE,
            valid_until DATE,
            description TEXT,
            active BOOLEAN DEFAULT 1
        )
    ''')
    
    db.commit()
    
    # Standard-Daten einfügen falls leer
    count = db.execute('SELECT COUNT(*) FROM loyalty_programs').fetchone()[0]
    if count == 0:
        # Payback
        db.execute('''
            INSERT INTO loyalty_programs (name, point_value, description) 
            VALUES (?, ?, ?)
        ''', ('Payback', 0.01, '1 Punkt = 0,01 EUR'))
        
        # Miles & More
        db.execute('''
            INSERT INTO loyalty_programs (name, point_value, description) 
            VALUES (?, ?, ?)
        ''', ('Miles & More', 0.02, '1 Meile ≈ 0,02 EUR'))
        
        # Avios
        db.execute('''
            INSERT INTO loyalty_programs (name, point_value, description) 
            VALUES (?, ?, ?)
        ''', ('Avios', 0.015, '1 Avios ≈ 0,015 EUR'))
        
        db.commit()
        
        # Standard Shop-Loyalty
        # Amazon + Payback (1 Punkt pro 2€ = 0.5 Punkte pro Euro)
        db.execute('''
            INSERT INTO shop_loyalty 
            (shop_name, loyalty_program_id, points_per_euro, valid_from, valid_until, conditions)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', ('Amazon', 1, 0.5, '2024-01-01', '2099-12-31', 'Standard: 1 Punkt pro 2€ Einkauf'))
        
        # Otto + Payback (Standard 1 Punkt pro Euro)
        db.execute('''
            INSERT INTO shop_loyalty 
            (shop_name, loyalty_program_id, points_per_euro, valid_from, valid_until, conditions)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', ('Otto', 1, 1.0, '2024-01-01', '2099-12-31', 'Standard: 1 Punkt pro 1€ Einkauf'))
        
        db.commit()
    
    db.close()

def get_loyalty_for_shop(shop_name):
    """Hole aktive Loyalty-Info für Shop"""
    db = get_db()
    today = date.today().isoformat()
    
    result = db.execute('''
        SELECT sl.*, lp.name as program_name, lp.point_value, lp.logo_url
        FROM shop_loyalty sl
        JOIN loyalty_programs lp ON sl.loyalty_program_id = lp.id
        WHERE sl.shop_name = ? 
        AND sl.active = 1
        AND lp.active = 1
        AND sl.valid_from <= ?
        AND sl.valid_until >= ?
        ORDER BY sl.points_per_euro DESC
        LIMIT 1
    ''', (shop_name, today, today)).fetchone()
    
    db.close()
    return dict(result) if result else None

def calculate_loyalty(price, loyalty_info):
    """Berechne Loyalty Points und Cashback - KORREKT!"""
    if not loyalty_info:
        return None
    
    # EINFACHE BERECHNUNG:
    # Bei 20-fach Payback: points_per_euro = 20.0
    # Bei Standard Amazon: points_per_euro = 0.5
    
    total_points = price * loyalty_info['points_per_euro']
    
    # Geldwert (1 Punkt = 0.01 EUR)
    cashback_value = total_points * loyalty_info['point_value']
    
    # Echter Preis
    real_price = price - cashback_value
    
    # Ist es eine Sonderaktion? (Wenn mehr als 2 Punkte pro Euro)
    is_special = loyalty_info['points_per_euro'] > 2.0
    
    return {
        'program': loyalty_info['program_name'],
        'logo_url': loyalty_info['logo_url'],
        'points_per_euro': loyalty_info['points_per_euro'],
        'points': round(total_points, 0),
        'cashback_value': round(cashback_value, 2),
        'real_price': round(real_price, 2),
        'is_special': is_special,
        'conditions': loyalty_info['conditions']
    }

def search_amazon(query):
    """Amazon Suche via RapidAPI"""
    try:
        print(f"🔍 Amazon: {query}")
        url = f"https://{RAPIDAPI_HOST}/search"
        params = {'query': query, 'page': '1', 'country': 'DE'}
        headers = {
            'X-RapidAPI-Key': RAPIDAPI_KEY,
            'X-RapidAPI-Host': RAPIDAPI_HOST
        }
        
        response = requests.get(url, headers=headers, params=params, timeout=15)
        response.raise_for_status()
        data = response.json()
        
        products = []
        if 'data' in data and 'products' in data['data']:
            for item in data['data']['products'][:10]:
                try:
                    price_str = item.get('product_price', '').replace('€', '').replace(',', '.').strip()
                    if not price_str:
                        continue
                    price = float(price_str)
                    
                    rating = None
                    if item.get('product_star_rating'):
                        try:
                            rating = float(item['product_star_rating'])
                        except:
                            pass
                    
                    reviews = None
                    if item.get('product_num_ratings'):
                        try:
                            reviews = int(item['product_num_ratings'])
                        except:
                            pass
                    
                    products.append({
                        'title': item.get('product_title', 'Unbekannt'),
                        'price': price,
                        'currency': 'EUR',
                        'url': item.get('product_url', ''),
                        'image': item.get('product_photo', ''),
                        'shop': 'Amazon',
                        'rating': rating,
                        'reviews_count': reviews
                    })
                except Exception as e:
                    continue
        
        print(f"✅ Amazon: {len(products)} Produkte")
        return products
    except Exception as e:
        print(f"❌ Amazon Fehler: {e}")
        return []

@app.route('/')
def index():
    """Frontend"""
    return render_template('index.html')

@app.route('/admin')
def admin():
    """Admin Panel"""
    db = get_db()
    
    # Hole alle Daten
    programs = db.execute('SELECT * FROM loyalty_programs ORDER BY name').fetchall()
    shop_loyalty = db.execute('''
        SELECT sl.*, lp.name as program_name
        FROM shop_loyalty sl
        JOIN loyalty_programs lp ON sl.loyalty_program_id = lp.id
        ORDER BY sl.shop_name, sl.valid_from DESC
    ''').fetchall()
    coupons = db.execute('SELECT * FROM coupons ORDER BY shop_name, valid_until DESC').fetchall()
    
    db.close()
    
    return render_template('admin.html', 
                         programs=programs, 
                         shop_loyalty=shop_loyalty,
                         coupons=coupons)

@app.route('/api/search', methods=['GET'])
def search():
    """Produktsuche mit Loyalty-Berechnung"""
    query = request.args.get('q', '')
    if not query:
        return jsonify({'error': 'Suchbegriff fehlt'}), 400
    
    try:
        print(f"\n{'='*70}")
        print(f"🔍 Suche: {query}")
        print(f"{'='*70}\n")
        
        # Hole Produkte
        amazon_products = search_amazon(query)
        all_products = amazon_products
        
        # Füge Loyalty-Info hinzu
        for product in all_products:
            loyalty_info = get_loyalty_for_shop(product['shop'])
            if loyalty_info:
                loyalty_calc = calculate_loyalty(product['price'], loyalty_info)
                product['loyalty'] = loyalty_calc
                product['real_price'] = loyalty_calc['real_price']
            else:
                product['real_price'] = product['price']
        
        # Sortiere nach echtem Preis
        all_products.sort(key=lambda x: x['real_price'])
        
        print(f"✅ {len(all_products)} Produkte mit Loyalty berechnet\n")
        
        return jsonify({
            'query': query,
            'total_results': len(all_products),
            'products': all_products
        })
        
    except Exception as e:
        print(f"❌ Fehler: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/admin/shop-loyalty', methods=['POST'])
def add_shop_loyalty():
    """Füge Shop-Loyalty hinzu"""
    data = request.json
    
    db = get_db()
    db.execute('''
        INSERT INTO shop_loyalty 
        (shop_name, loyalty_program_id, points_per_euro, valid_from, valid_until, conditions, active)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    ''', (
        data['shop_name'],
        data['loyalty_program_id'],
        data['points_per_euro'],
        data['valid_from'],
        data['valid_until'],
        data.get('conditions', ''),
        data.get('active', 1)
    ))
    db.commit()
    db.close()
    
    return jsonify({'success': True})

@app.route('/api/admin/shop-loyalty/<int:id>', methods=['DELETE'])
def delete_shop_loyalty(id):
    """Lösche Shop-Loyalty"""
    db = get_db()
    db.execute('DELETE FROM shop_loyalty WHERE id = ?', (id,))
    db.commit()
    db.close()
    
    return jsonify({'success': True})

@app.route('/api/health')
def health():
    """Health Check"""
    return jsonify({
        'status': 'ok',
        'message': 'PreisJäger mit Loyalty-System läuft!',
        'features': ['Amazon', 'Loyalty Programs', 'Admin Panel']
    })

if __name__ == '__main__':
    init_db()
    
    port = int(os.environ.get('PORT', 10000))
    print("=" * 70)
    print("🚀 PreisJäger LOYALTY EDITION startet!")
    print("=" * 70)
    print(f"📍 Port: {port}")
    print("✅ API Key: Konfiguriert")
    print("💳 Loyalty: Payback, Miles & More, Avios")
    print("👤 Admin: http://localhost:{}/admin".format(port))
    print("=" * 70)
    
    app.run(host='0.0.0.0', port=port, debug=True)
