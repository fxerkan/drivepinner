"""Generate the bench dataset into ./data: 4 doc types (online + offline copies), a big dir, a many-small-files dir."""
import os, zipfile, zlib, struct, random
R = random.Random(42)
def noise(n): return R.randbytes(n)
CT = '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Default Extension="bin" ContentType="application/octet-stream"/>%s</Types>'
def docx(p, mb):
    with zipfile.ZipFile(p, "w", zipfile.ZIP_STORED) as z:
        z.writestr("[Content_Types].xml", CT % '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>')
        z.writestr("_rels/.rels", '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="r1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr("word/document.xml", '<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>EDIT0</w:t></w:r></w:p></w:body></w:document>')
        z.writestr("word/media/blob.bin", noise(mb << 20))
def xlsx(p, mb):
    with zipfile.ZipFile(p, "w", zipfile.ZIP_STORED) as z:
        z.writestr("[Content_Types].xml", CT % '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>')
        z.writestr("_rels/.rels", '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="r1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/workbook.xml", '<?xml version="1.0"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="S" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>')
        rows = "".join(f'<row r="{i}"><c r="A{i}"><v>{i}</v></c></row>' for i in range(1, 2001))
        z.writestr("xl/worksheets/sheet1.xml", f'<?xml version="1.0"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>{rows}</sheetData></worksheet><!--EDIT0-->')
        z.writestr("xl/media/blob.bin", noise(mb << 20))
def png(p, mb):
    w = 1024; h = (mb << 20) // (w * 3)
    raw = b"".join(b"\0" + noise(w * 3) for _ in range(h))
    ch = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    open(p, "wb").write(b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + ch(b"IDAT", zlib.compress(raw, 1)) + ch(b"IEND", b""))
def pdf(p, mb):
    s = noise(mb << 20)
    body = [b"%PDF-1.4\n", b"1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n", b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n",
            b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]>>endobj\n", b"4 0 obj<</Length %d>>stream\n" % len(s) + s + b"\nendstream endobj\n"]
    out = b"".join(body)
    open(p, "wb").write(out + b"xref\n0 5\ntrailer<</Size 5/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF\n" % len(out))
os.makedirs("data/docs", exist_ok=True)
for state in ("online", "offline"):
    d = f"data/docs/{state}"; os.makedirs(d, exist_ok=True)
    docx(f"{d}/rapor.docx", 4); xlsx(f"{d}/tablo.xlsx", 3); png(f"{d}/resim.png", 5); pdf(f"{d}/belge.pdf", 6)
os.makedirs("data/big", exist_ok=True)
with open("data/big/buyuk.bin", "wb") as f:
    for _ in range(200): f.write(noise(1 << 20))
for i in range(400):
    d = f"data/small/k{i // 50:02d}"; os.makedirs(d, exist_ok=True)
    open(f"{d}/f{i:03d}.txt", "wb").write(noise(R.randint(1, 20) << 10))
print("ok")
