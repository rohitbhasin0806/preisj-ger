from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import requests
import os

app = Flask(__name__, static_folder='.')
CORS(app)

# RapidAPI Configuration - Dein API Key
API_KEY = 'db401c1b6bmsh972c950e3083436p1b2c1fjsn641ac13745ef'
API_HOST = 'real-time-amazon-data.p.rapidapi.com'

@app.route('/')
def index():
    """Serve the main HTML page"""
    return send_from_directory('.', 'index.html')

@app.route('/api/search', methods=['GET'])
def search():
    """Search Amazon products via RapidAPI"""
    query = request.args.get('q', '')
    
    if not query:
        return jsonify({'error': 'Suchbegriff fehlt'}), 400
    
    try:
        print(f"🔍 Suche nach: {query}")
        
        url = f"https://{API_HOST}/search"
        params = {
            'query': query,
            'page': '1',
            'country': 'DE',
            'sort_by': 'RELEVANCE',
            'product_condition': 'ALL'
        }
        headers = {
            'X-RapidAPI-Key': API_KEY,
            'X-RapidAPI-Host': API_HOST
        }
        
        response = requests.get(url, headers=headers, params=params, timeout=15)
        response.raise_for_status()
        
        data = response.json()
        
        products = []
        if 'data' in data and 'products' in data['data']:
            for item in data['data']['products'][:20]:
                try:
                    # Extract price
                    price_str = item.get('product_price', '').replace('€', '').replace(',', '.').strip()
                    if not price_str:
                        continue
                    
                    try:
                        price = float(price_str)
                    except:
                        continue
                    
                    # Rating
                    rating = None
                    if item.get('product_star_rating'):
                        try:
                            rating = float(item['product_star_rating'])
                        except:
                            pass
                    
                    # Reviews
                    reviews = None
                    if item.get('product_num_ratings'):
                        try:
                            reviews = int(item['product_num_ratings'])
                        except:
                            pass
                    
                    product = {
                        'title': item.get('product_title', 'Unbekannt'),
                        'price': price,
                        'currency': 'EUR',
                        'url': item.get('product_url', ''),
                        'image': item.get('product_photo', ''),
                        'shop': 'Amazon',
                        'rating': rating,
                        'reviews_count': reviews
                    }
                    
                    products.append(product)
                    
                except Exception as e:
                    print(f"⚠️  Fehler bei Produkt: {e}")
                    continue
        
        # Sort by price
        products = sorted(products, key=lambda x: x['price'])
        
        print(f"✅ {len(products)} Produkte gefunden")
        
        return jsonify({
            'query': query,
            'total_results': len(products),
            'products': products
        })
        
    except Exception as e:
        print(f"❌ Fehler: {e}")
        return jsonify({
            'error': 'Fehler beim Abrufen der Daten',
            'details': str(e)
        }), 500

@app.route('/api/health', methods=['GET'])
def health():
    """Health check endpoint"""
    return jsonify({
        'status': 'ok',
        'message': 'PreisJäger läuft auf Render!',
        'api_configured': True
    })

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 10000))
    print("=" * 70)
    print("🚀 PreisJäger startet auf Render.com")
    print("=" * 70)
    print(f"📍 Port: {port}")
    print("✅ API Key: Konfiguriert")
    print("=" * 70)
    app.run(host='0.0.0.0', port=port)
