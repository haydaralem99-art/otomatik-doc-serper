import os
import json
import requests
from flask import Flask, request, jsonify, render_template_string

app = Flask(__name__)

HTML_PAGE = """<!doctype html>
<html lang="tr">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Otomatik Doc & Tablo Oluşturucu (Serper)</title>
  <style>
    body { font-family: Arial, sans-serif; background: #0f172a; color: #f8fafc; margin: 0; padding: 24px; }
    .box { max-width: 960px; margin: 0 auto; background: #1e293b; padding: 24px; border-radius: 12px; }
    h1 { margin-top: 0; font-size: 22px; color: #38bdf8; }
    textarea { width: 100%; box-sizing: border-box; border-radius: 8px; border: 1px solid #475569; background: #0f172a; color: #f8fafc; padding: 12px; font-size: 14px; }
    button { background: #38bdf8; color: #0f172a; border: none; padding: 12px 20px; border-radius: 8px; font-weight: bold; cursor: pointer; margin-top: 12px; margin-right: 8px; }
    button.sec { background: #22c55e; color: #052e16; }
    .panel { margin-top: 20px; background: #0f172a; padding: 16px; border-radius: 8px; border: 1px solid #334155; }
    pre { white-space: pre-wrap; word-wrap: break-word; font-size: 13px; line-height: 1.5; }
    .status { margin-top: 10px; font-size: 13px; color: #cbd5e1; }
  </style>
</head>
<body>
  <div class="box">
    <h1>Otomatik Doc & E-Tablo Oluşturucu</h1>
    <p>Fikrini ve yapmak istediğin sistemi yaz; Serper aramasıyla beslenen düzenli Doc ve E-Tablolar'a yapıştırılacak tablo anında oluşsun.</p>
    <textarea id="idea" rows="5" placeholder="Örnek: Yapay zeka destekli randevu ve müşteri takip sistemi kurmak istiyorum..."></textarea>
    <div>
      <button onclick="generateDoc()">Otomatik Doc & Tablo Oluştur</button>
      <button class="sec" onclick="copyText('tsvOut')">E-Tabloya Kopyala</button>
      <button class="sec" onclick="copyText('docOut')">Doc Metnini Kopyala</button>
    </div>
    <div class="status" id="status"></div>

    <div class="panel">
      <strong>E-Tablolar (Sheets) Hücre Formatı (Doğrudan Yapıştır):</strong>
      <pre id="tsvOut"></pre>
    </div>

    <div class="panel">
      <strong>Düzenli Doc Taslağı:</strong>
      <pre id="docOut"></pre>
    </div>
  </div>

  <script>
    async function generateDoc() {
      const idea = document.getElementById("idea").value.trim();
      const status = document.getElementById("status");
      if (!idea) { status.textContent = "Lütfen önce bir fikir yaz."; return; }
      status.textContent = "Serper ile araştırılıyor ve doküman hazırlanıyor...";
      const res = await fetch("/api/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ idea })
      });
      const data = await res.json();
      if (!res.ok) { status.textContent = "Hata: " + (data.error || "Bilinmeyen hata"); return; }
      document.getElementById("tsvOut").textContent = data.tsv;
      document.getElementById("docOut").textContent = data.doc;
      status.textContent = "Hazır! İster E-Tabloya ister Doc alanına tek tıkla kopyalayabilirsin.";
    }

    function copyText(id) {
      const txt = document.getElementById(id).textContent;
      if (!txt) return;
      navigator.clipboard.writeText(txt);
      document.getElementById("status").textContent = "Panoya kopyalandı! Şimdi hedef alana Ctrl+V ile yapıştırabilirsin.";
    }
  </script>
</body>
</html>
"""

def serper_search(query, api_key):
    if not api_key:
        return []
    r = requests.post(
        "https://google.serper.dev/search",
        headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
        json={"q": query, "num": 5},
        timeout=15,
    )
    r.raise_for_status()
    data = r.json()
    items = []
    for item in data.get("organic", [])[:5]:
        items.append({
            "title": item.get("title", ""),
            "link": item.get("link", ""),
            "snippet": item.get("snippet", ""),
        })
    return items

@app.route("/")
def index():
    return render_template_string(HTML_PAGE)

@app.route("/api/generate", methods=["POST"])
def api_generate():
    body = request.get_json(silent=True) or {}
    idea = (body.get("idea") or "").strip()
    if not idea:
        return jsonify({"error": "Fikir alanı boş olamaz."}), 400

    api_key = os.environ.get("SERPER_API_KEY", "").strip()
    results = []
    search_error = ""
    try:
        results = serper_search(idea, api_key)
    except Exception as e:
        search_error = str(e)

    line = "=" * 60
    doc_lines = [
        line,
        "OTOMATİK SİSTEM & FİKİR DOKÜMANI",
        line,
        f"Ana Fikir: {idea}",
        "",
        "-" * 60,
        "1. ÖZET VE AMAÇ",
        "-" * 60,
        f"Bu doküman '{idea}' fikrini hızlıca hayata geçirmek için otomatik oluşturulmuştur.",
        "",
        "-" * 60,
        "2. SERPER ARAŞTIRMA BULGULARI",
        "-" * 60,
    ]

    tsv_rows = ["Bölüm\tBaşlık\tDetay / Kaynak"]
    tsv_rows.append(f"Genel\tAna Fikir\t{idea.replace(chr(9), ' ')}")

    if results:
        for idx, item in enumerate(results, 1):
            doc_lines.append(f"{idx}. {item['title']} -> {item['link']}")
            if item["snippet"]:
                doc_lines.append(f"   Özet: {item['snippet']}")
            clean_snip = item["snippet"].replace("\t", " ").replace("\n", " ")
            tsv_rows.append(f"Araştırma {idx}\t{item['title']}\t{clean_snip} ({item['link']})")
    else:
        not_msg = f"Serper sonucu alınamadı ({search_error})" if search_error else "SERPER_API_KEY tanımlı değil veya sonuç boş."
        doc_lines.append(not_msg)
        tsv_rows.append(f"Araştırma\tDurum\t{not_msg}")

    doc_lines.extend([
        "",
        "-" * 60,
        "3. UYGULAMA ADIMLARI",
        "-" * 60,
        "1. Temel akışı ve kullanıcı ekranını netleştir.",
        "2. Serper araştırma bulgularına göre öne çıkan özellikleri seç.",
        "3. İlk çalışan sürümü yayına alıp kullanıcı geri bildirimi topla.",
        line,
    ])

    tsv_rows.append("Adım 1\tKapsam\tTemel akışı ve kullanıcı ekranını netleştir.")
    tsv_rows.append("Adım 2\tAraştırma\tSerper bulgularına göre öne çıkan özellikleri seç.")
    tsv_rows.append("Adım 3\tYayın\tİlk çalışan sürümü yayına alıp test et.")

    return jsonify({
        "doc": "\n".join(doc_lines),
        "tsv": "\n".join(tsv_rows),
    })

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
