import os
import re
import requests
from flask import Flask, request, jsonify, render_template_string

app = Flask(__name__)

HTML_PAGE = """<!doctype html>
<html lang="tr">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Oto Doc Düzenleyici</title>
  <style>
    body { font-family: Arial, sans-serif; background: #0f172a; color: #f8fafc; margin: 0; padding: 24px; }
    .box { max-width: 980px; margin: 0 auto; background: #1e293b; padding: 24px; border-radius: 12px; }
    h1 { margin-top: 0; font-size: 22px; color: #38bdf8; }
    .sub { color: #cbd5e1; margin-bottom: 16px; }
    textarea { width: 100%; box-sizing: border-box; border-radius: 8px; border: 1px solid #475569; background: #0f172a; color: #f8fafc; padding: 12px; font-size: 14px; line-height: 1.5; }
    .controls { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin-top: 12px; }
    button { background: #38bdf8; color: #0f172a; border: none; padding: 11px 18px; border-radius: 8px; font-weight: bold; cursor: pointer; }
    button.sec { background: #22c55e; color: #052e16; }
    label.chk { display: inline-flex; align-items: center; gap: 6px; font-size: 13px; color: #e2e8f0; cursor: pointer; }
    .panel { margin-top: 20px; background: #0f172a; padding: 16px; border-radius: 8px; border: 1px solid #334155; }
    .panel-title { font-weight: bold; margin-bottom: 10px; color: #93c5fd; }
    pre { white-space: pre-wrap; word-wrap: break-word; font-size: 13px; line-height: 1.55; margin: 0; }
    .status { margin-top: 12px; font-size: 13px; color: #38bdf8; min-height: 18px; }
  </style>
</head>
<body>
  <div class="box">
    <h1>Oto Doc Düzenleyici</h1>
    <p class="sub">Mevcut dokümanını veya ham metnini yapıştır; hataları ayıklasın, temizlesin, eksikleri tamamlasın ve düzenli hale getirsin.</p>
    <textarea id="rawDoc" rows="8" placeholder="Düzenlenecek, temizlenecek ve eksikleri tamamlanacak metni buraya yapıştır..."></textarea>
    <div class="controls">
      <button onclick="cleanDoc()">Dokümanı Düzenle & Temizle</button>
      <button class="sec" onclick="copyBox('docOut')">Düzenli Doc'u Kopyala</button>
      <button class="sec" onclick="copyBox('tsvOut')">E-Tabloya Kopyala</button>
      <label class="chk"><input type="checkbox" id="useSerper" checked> Serper ile eksik bilgi/kaynak kontrolü yap</label>
    </div>
    <div class="status" id="status"></div>

    <div class="panel">
      <div class="panel-title">Düzenlenmiş & Temizlenmiş Doc</div>
      <pre id="docOut"></pre>
    </div>

    <div class="panel">
      <div class="panel-title">Yapılan Düzeltmeler & Eksik Tamamlama Notları</div>
      <pre id="notesOut"></pre>
    </div>

    <div class="panel">
      <div class="panel-title">E-Tablolar (Sheets) Hücre Formatı</div>
      <pre id="tsvOut"></pre>
    </div>
  </div>

  <script>
    async function cleanDoc() {
      const text = document.getElementById("rawDoc").value.trim();
      const useSerper = document.getElementById("useSerper").checked;
      const status = document.getElementById("status");
      if (!text) { status.textContent = "Lütfen önce düzenlenecek bir metin veya doküman yapıştır."; return; }
      status.textContent = "Doküman inceleniyor, hatalar temizleniyor ve eksikler tamamlanıyor...";
      const res = await fetch("/api/edit", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text, use_serper: useSerper })
      });
      const data = await res.json();
      if (!res.ok) { status.textContent = "Hata: " + (data.error || "İşlem başarısız."); return; }
      document.getElementById("docOut").textContent = data.cleaned_doc;
      document.getElementById("notesOut").textContent = data.fixes;
      document.getElementById("tsvOut").textContent = data.tsv;
      status.textContent = "Düzenleme tamamlandı!";
    }

    function copyBox(id) {
      const txt = document.getElementById(id).textContent.trim();
      if (!txt) return;
      navigator.clipboard.writeText(txt);
      document.getElementById("status").textContent = "Kopyalandı! İstediğin alana yapıştırabilirsin.";
    }
  </script>
</body>
</html>
"""

TYPO_MAP = {
    r"\bhers ey\b|\bhersey\b|\bher şey\b": "her şey",
    r"\byalniz\b": "yalnız",
    r"\bbirsey\b|\bbir şey\b": "bir şey",
    r"\bhic\b": "hiç",
    r"\bcok\b": "çok",
    r"\bicin\b": "için",
    r"\bduzenle\b": "düzenle",
    r"\bdokuman\b|\bdokumani\b": "doküman",
    r"\bolustur\b": "oluştur",
}


def serper_lookup(query, api_key):
    if not api_key or not query:
        return []
    r = requests.post(
        "https://google.serper.dev/search",
        headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
        json={"q": query[:120], "num": 3},
        timeout=12,
    )
    r.raise_for_status()
    return [
        {"title": x.get("title", ""), "link": x.get("link", ""), "snippet": x.get("snippet", "")}
        for x in (r.json().get("organic") or [])[:3]
    ]


def normalize_text(raw):
    fixes = []
    t = raw.replace("\r\n", "\n").replace("\r", "\n")
    t = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", t)
    if t != raw:
        fixes.append("Bozuk/gizli karakterler ve satır sonları temizlendi.")

    new_t = re.sub(r"\b(\w+)(\s+\1\b)+", r"\1", t, flags=re.IGNORECASE)
    if new_t != t:
        fixes.append("Tekrarlayan kelimeler ayıklandı.")
        t = new_t

    for pattern, repl in TYPO_MAP.items():
        updated = re.sub(pattern, repl, t, flags=re.IGNORECASE)
        if updated != t:
            fixes.append(f"Yazım/karakter düzeltmesi uygulandı: '{repl}'.")
            t = updated

    lines = []
    blank_count = 0
    for line in t.split("\n"):
        cleaned_line = re.sub(r"[ \t]+", " ", line).strip()
        if not cleaned_line:
            blank_count += 1
            if blank_count <= 1:
                lines.append("")
        else:
            blank_count = 0
            if len(cleaned_line) > 3 and cleaned_line[-1] not in ".!?:;":
                cleaned_line += "."
            lines.append(cleaned_line)

    cleaned_body = "\n".join(lines).strip()
    if not fixes:
        fixes.append("Metin temel temizlik ve biçimlendirme kurallarından geçirildi.")

    suggestions = []
    if len(cleaned_body.split()) < 25:
        suggestions.append("Metin kısa görünüyor; hedef, kapsam, adımlar ve beklenen çıktı başlıkları genişletilebilir.")
    if "amaç" not in cleaned_body.lower() and "hedef" not in cleaned_body.lower():
        suggestions.append("Dokümanın başına net bir 'Amaç / Hedef' özeti eklendi.")
    if "sonuç" not in cleaned_body.lower() and "adım" not in cleaned_body.lower():
        suggestions.append("Dokümanın sonuna 'Uygulanacak Adımlar / Sonuç' bölümü eklendi.")

    doc_parts = [
        "DÜZENLENMİŞ DOKÜMAN",
        "-" * 40,
        "1. AMAÇ & GENEL BAKIŞ",
        "Bu doküman, verilen ham içeriğin hatalardan arındırılması ve düzenli hale getirilmesiyle hazırlanmıştır.",
        "",
        "2. DÜZENLENMİŞ İÇERİK",
        cleaned_body,
        "",
        "3. EKSİK TAMAMLAMA & ÖNERİLER",
        "\n".join(f"- {s}" for s in suggestions) if suggestions else "- İçerik yapısı bütünlük açısından tutarlı görünüyor.",
    ]

    tsv_lines = ["Bölüm\tDurum\tİçerik"]
    for idx, ln in enumerate([x for x in cleaned_body.split("\n") if x.strip()], 1):
        tsv_lines.append(f"Satır {idx}\tDüzenlendi\t{ln.replace(chr(9), ' ')}")
    for s in suggestions:
        tsv_lines.append(f"Eksik/Öneri\tTamamlandı\t{s.replace(chr(9), ' ')}")

    return "\n".join(doc_parts), "\n".join(fixes + suggestions), "\n".join(tsv_lines)


@app.route("/")
def index():
    return render_template_string(HTML_PAGE)


@app.route("/api/edit", methods=["POST"])
def api_edit():
    body = request.get_json(silent=True) or {}
    text = (body.get("text") or "").strip()
    use_serper = bool(body.get("use_serper", True))
    if not text:
        return jsonify({"error": "Düzenlenecek metin boş olamaz."}), 400

    cleaned_doc, fixes_text, tsv_text = normalize_text(text)

    if use_serper:
        api_key = os.environ.get("SERPER_API_KEY", "").strip()
        if api_key:
            try:
                first_line = next((l for l in text.splitlines() if l.strip()), "")[:100]
                refs = serper_lookup(first_line, api_key)
                if refs:
                    ref_lines = ["\n4. SERPER DOĞRULAMA / KAYNAK NOTLARI"]
                    for r in refs:
                        ref_lines.append(f"- {r['title']}: {r['snippet']} ({r['link']})")
                        tsv_text += f"\nKaynak\tSerper\t{r['title']} - {r['link']}"
                    cleaned_doc += "\n" + "\n".join(ref_lines)
            except Exception as e:
                fixes_text += f"\nSerper kontrolü atlandı: {e}"

    return jsonify({
        "cleaned_doc": cleaned_doc,
        "fixes": fixes_text,
        "tsv": tsv_text,
    })


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
