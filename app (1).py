import os
import sqlite3
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup
from flask import Flask, request, redirect, render_template_string, flash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret")
DB = os.environ.get("DATABASE_PATH", "loot_deals.db")

MARKETPLACES = ("amazon.in", "flipkart.com", "meesho.com", "myntra.com")

HTML = r"""<!doctype html>
<html lang="en"><head>
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>LOOT DEALS</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#101010;color:#f5f5f5;font-family:Arial,sans-serif;padding:18px;max-width:850px;margin:auto}
h1{text-align:center;color:#f5c542;letter-spacing:2px}.sub{text-align:center;color:#aaa}
.card{background:#202020;border:1px solid #333;border-radius:13px;padding:16px;margin:16px 0}
input,textarea,button{width:100%;padding:12px;margin:7px 0;border:0;border-radius:8px;font:inherit}
input,textarea{background:#303030;color:white;border:1px solid #444}textarea{min-height:75px;resize:vertical}
button{background:#f5c542;color:#111;font-weight:bold;cursor:pointer}.links{display:flex;gap:12px;flex-wrap:wrap;margin-top:10px}.links a{color:#f5c542}
.small{color:#aaa;font-size:13px}.notice{background:#292515;border:1px solid #6e5b1b;padding:10px;border-radius:8px;margin:10px 0}
</style></head><body>
<h1>LOOT DEALS</h1><p class="sub">Product Deal Manager</p>
{% with messages=get_flashed_messages() %}{% for message in messages %}<div class="notice">{{message}}</div>{% endfor %}{% endwith %}
<div class="card"><h3>Add a product</h3>
<form method="post" action="/add">
<input name="url" type="url" placeholder="Amazon / Flipkart / Meesho / Myntra product URL" required>
<input name="affiliate" type="url" placeholder="Paste your LehLah affiliate link" required>
<button type="submit">ADD PRODUCT</button></form>
<p class="small">Generate your affiliate link using LehLah separately, then paste it above.</p></div>
{% for p in products %}<div class="card">
<form method="post" action="/edit/{{p['id']}}">
<input name="title" value="{{p['title']}}" placeholder="Product title">
<input name="price" value="{{p['price']}}" placeholder="Price">
<textarea name="description" placeholder="Product description">{{p['description']}}</textarea>
<button type="submit">SAVE DETAILS</button></form>
<p class="small">Status: <b>{{p['status']}}</b></p>
<p><a href="{{p['affiliate']}}" target="_blank" rel="noopener">Open affiliate link</a></p>
<div class="card"><b>WhatsApp caption</b>
<pre id="caption{{p['id']}}" style="white-space:pre-wrap;font:inherit">🔥 {{p['title']}}
💰 Price: {{p['price']}}

{{p['description']}}

🛒 Buy here:
{{p['affiliate']}}

#LootDeals</pre>
<button type="button" onclick="copyCaption('caption{{p['id']}}')">COPY CAPTION</button></div>
<div class="links"><a href="/status/{{p['id']}}/Posted">Mark posted</a><a href="/status/{{p['id']}}/Skipped">Skip</a><a href="/status/{{p['id']}}/Draft">Mark draft</a><a href="/delete/{{p['id']}}" onclick="return confirm('Delete this deal?')">Delete</a></div>
</div>{% else %}<p class="sub">No products added yet.</p>{% endfor %}
<script>
function copyCaption(id){const el=document.getElementById(id);const text=el.innerText;if(navigator.clipboard&&window.isSecureContext){navigator.clipboard.writeText(text).then(()=>alert('Caption copied!')).catch(()=>fallbackCopy(text));}else{fallbackCopy(text);}}
function fallbackCopy(text){const area=document.createElement('textarea');area.value=text;document.body.appendChild(area);area.select();try{document.execCommand('copy');alert('Caption copied!')}catch(e){alert('Please select and copy the caption manually.')}area.remove();}
</script></body></html>"""


def connect_db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.execute("""CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        url TEXT NOT NULL UNIQUE,
        affiliate TEXT NOT NULL,
        title TEXT NOT NULL,
        price TEXT NOT NULL,
        description TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'Draft'
    )""")
    return con


def valid_marketplace_url(url):
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        return parsed.scheme in ("http", "https") and any(
            host == domain or host.endswith("." + domain)
            for domain in MARKETPLACES
        )
    except ValueError:
        return False


def fetch_product_details(url):
    title = "Product title (edit manually)"
    price = "Update price manually"
    description = "Check the product details and update this description."
    try:
        response = requests.get(
            url,
            headers={"User-Agent": "Mozilla/5.0 (compatible; LootDeals/1.0)"},
            timeout=12,
        )
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        tag = soup.find("meta", property="og:title")
        if tag and tag.get("content"):
            title = tag["content"].strip()
        tag = soup.find("meta", property="og:description")
        if tag and tag.get("content"):
            description = tag["content"].strip()
        for key in ("product:price:amount", "og:price:amount"):
            tag = soup.find("meta", property=key)
            if tag and tag.get("content"):
                price = tag["content"].strip()
                break
    except requests.RequestException:
        pass
    return title, price, description


@app.route("/", methods=["GET"])
def home():
    with connect_db() as con:
        products = con.execute("SELECT * FROM products ORDER BY id DESC").fetchall()
    return render_template_string(HTML, products=products)


@app.route("/add", methods=["POST"])
def add_product():
    url = request.form.get("url", "").strip()
    affiliate = request.form.get("affiliate", "").strip()
    if not valid_marketplace_url(url):
        flash("Please enter a valid Amazon.in, Flipkart, Meesho or Myntra product URL.")
        return redirect("/")
    parsed_affiliate = urlparse(affiliate)
    if parsed_affiliate.scheme not in ("http", "https") or not parsed_affiliate.netloc:
        flash("Please enter a valid LehLah affiliate link.")
        return redirect("/")
    title, price, description = fetch_product_details(url)
    try:
        with connect_db() as con:
            con.execute(
                "INSERT INTO products(url,affiliate,title,price,description) VALUES(?,?,?,?,?)",
                (url, affiliate, title, price, description),
            )
        flash("Product saved. Check and edit its details before sharing.")
    except sqlite3.IntegrityError:
        flash("This product URL has already been added.")
    return redirect("/")


@app.route("/edit/<int:product_id>", methods=["POST"])
def edit_product(product_id):
    with connect_db() as con:
        con.execute(
            "UPDATE products SET title=?, price=?, description=? WHERE id=?",
            (request.form.get("title", "").strip(),
             request.form.get("price", "").strip(),
             request.form.get("description", "").strip(), product_id),
        )
    flash("Product details updated.")
    return redirect("/")


@app.route("/status/<int:product_id>/<status>")
def update_status(product_id, status):
    if status not in ("Draft", "Posted", "Skipped"):
        return redirect("/")
    with connect_db() as con:
        con.execute("UPDATE products SET status=? WHERE id=?", (status, product_id))
    return redirect("/")


@app.route("/delete/<int:product_id>")
def delete_product(product_id):
    with connect_db() as con:
        con.execute("DELETE FROM products WHERE id=?", (product_id,))
    flash("Product deleted.")
    return redirect("/")


# Create the database table when the app starts, including under Gunicorn.
with connect_db():
    pass

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
