"""Ekspor hasil FCM + Mamdani: CSV/XLSX per pelanggan (FR-20) dan laporan ringkas PDF (FR-21)."""
from datetime import datetime, timezone
from io import BytesIO

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.services.fuzzy_mamdani import LEVELS

FEATURES = ["recency", "frequency", "monetary"]


# ---------------------------------------------------------------------------
# Tabel data
# ---------------------------------------------------------------------------
def results_frame(rows, model: dict) -> pd.DataFrame:
    """rows: iterable (customer_id, result dict dari SegmentResult)."""
    names = model["names"]
    records = []
    for customer_id, r in rows:
        rec = {"customer_id": customer_id,
               "recency": int(r["recency"]), "frequency": int(r["frequency"]),
               "monetary": round(float(r["monetary"]), 2),
               "segment": r["segment"], "segment_degree": round(r["segment_degree"], 4)}
        rec.update({f"membership_{n}": round(u, 4) for n, u in zip(names, r["membership"])})
        rec.update({"loyalty_score": round(r["loyalty_score"], 2), "level": r["level"],
                    "dominant_rule": r["dominant_rule"], "activation": round(r["activation"], 4),
                    "recommended_action": r["recommended_action"]})
        records.append(rec)
    return pd.DataFrame.from_records(records)


def segment_summary(df: pd.DataFrame, names: list[str]) -> pd.DataFrame:
    total_sales = df["monetary"].sum() or 1.0
    rows = []
    for name in names:
        sub = df[df["segment"] == name]
        if sub.empty:
            rows.append({"segment": name, "customers": 0})
            continue
        rows.append({
            "segment": name, "customers": len(sub), "pct_customers": round(100 * len(sub) / len(df), 2),
            "mean_recency": round(sub["recency"].mean(), 1), "mean_frequency": round(sub["frequency"].mean(), 2),
            "mean_monetary": round(sub["monetary"].mean(), 2), "total_monetary": round(sub["monetary"].sum(), 2),
            "pct_revenue": round(100 * sub["monetary"].sum() / total_sales, 2),
            "mean_loyalty_score": round(sub["loyalty_score"].mean(), 2),
            "mean_segment_degree": round(sub["segment_degree"].mean(), 4),
            "main_action": sub["recommended_action"].mode().iat[0],
        })
    return pd.DataFrame(rows)


def level_summary(df: pd.DataFrame) -> pd.DataFrame:
    counts = df["level"].value_counts()
    return pd.DataFrame([{"level": lv, "customers": int(counts.get(lv, 0)),
                          "pct_customers": round(100 * counts.get(lv, 0) / len(df), 2)} for lv in LEVELS])


def metrics_frame(metrics: dict) -> pd.DataFrame:
    notes = {"fpc": "Fuzzy Partition Coefficient (makin tinggi makin tegas)",
             "pe": "Partition Entropy (makin rendah makin baik)",
             "xie_beni": "Xie-Beni (makin rendah makin baik)",
             "silhouette": "Silhouette pada label argmax (makin tinggi makin baik)",
             "dbi": "Davies-Bouldin Index (makin rendah makin baik)",
             "rule_coverage": "Proporsi pelanggan dengan minimal satu aturan aktif"}
    rows = [{"metric": k, "value": metrics.get(k), "note": v} for k, v in notes.items()]
    for k, v in (metrics.get("spearman") or {}).items():
        rows.append({"metric": f"spearman_{k}", "value": v, "note": f"Korelasi Spearman skor loyalitas vs {k}"})
    for k, v in (metrics.get("fraction_changed_level") or {}).items():
        rows.append({"metric": f"sensitivity_x{k}", "value": v,
                     "note": f"Proporsi pelanggan berubah level bila puncak MF dikali {k}"})
    return pd.DataFrame(rows)


def membership_frame(model: dict) -> pd.DataFrame:
    return pd.DataFrame([{"variable": f, "rendah": p[0], "sedang": p[1], "tinggi": p[2]}
                         for f, p in model["membership_functions"].items()])


# ---------------------------------------------------------------------------
# CSV / XLSX
# ---------------------------------------------------------------------------
def to_csv(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8-sig")       # BOM agar Excel membaca UTF-8 dengan benar


def to_xlsx(df: pd.DataFrame, model: dict) -> bytes:
    buf = BytesIO()
    sheets = {
        "Pelanggan": df,
        "Ringkasan Segmen": segment_summary(df, model["names"]),
        "Level Loyalitas": level_summary(df),
        "Evaluasi": metrics_frame(model["metrics"]),
        "Fungsi Keanggotaan": membership_frame(model),
        "Aturan": pd.DataFrame(model["rules"]),
    }
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        for name, frame in sheets.items():
            frame.to_excel(writer, sheet_name=name, index=False)
            ws = writer.sheets[name]
            ws.freeze_panes = "A2"
            for col in ws.columns:
                width = max(len(str(c.value)) if c.value is not None else 0 for c in col[:200])
                ws.column_dimensions[col[0].column_letter].width = min(max(10, width + 2), 60)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------
def _num(value, digits=2) -> str:
    """Format angka gaya Indonesia: 1.234,56"""
    if value is None:
        return "-"
    return f"{value:,.{digits}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _table(data, widths=None, right=()):
    """right: indeks kolom angka yang rata kanan."""
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8.5),
        ("FONT", (0, 1), (-1, -1), "Helvetica", 8.5),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f3a5f")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f2f5f9")]),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#c8d0da")),
        *[("ALIGN", (c, 1), (c, -1), "RIGHT") for c in right],
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return t


def to_pdf(df: pd.DataFrame, model: dict, analysis) -> bytes:
    styles = getSampleStyleSheet()
    h1, h2, body = styles["Title"], styles["Heading2"], styles["BodyText"]
    small = styles["BodyText"].clone("small", fontSize=8, leading=10)
    summary = analysis.summary or {}
    metrics = model["metrics"]
    story = [Paragraph("Laporan Segmentasi Pelanggan ORBIT", h1),
             Paragraph("Fuzzy C-Means + Fuzzy Inference System Mamdani", body), Spacer(1, 8)]

    story += [Paragraph("1. Ringkasan data", h2), _table([
        ["Keterangan", "Nilai"],
        ["File", analysis.filename],
        ["ID analisis", analysis.id],
        ["Dibuat laporan", datetime.now(timezone.utc).strftime("%d-%m-%Y %H:%M UTC")],
        ["Periode transaksi", f"{(summary.get('date_start') or '-')[:10]} s.d. {(summary.get('date_end') or '-')[:10]}"],
        ["Baris mentah / bersih", f"{_num(analysis.raw_rows, 0)} / {_num(analysis.clean_rows, 0)}"],
        ["Jumlah pelanggan", _num(len(df), 0)],
        ["Total nilai belanja", _num(df['monetary'].sum())],
    ], widths=[5 * cm, 11 * cm])]

    peaks = model["membership_functions"]
    story += [Paragraph("2. Parameter model", h2), _table([
        ["Parameter", "Nilai"],
        ["FCM segmentasi", f"c = {model['c']}, m = {model['m']}, seed = {model['seed']}, "
                           f"iterasi = {model['iterations']}, konvergen = {'ya' if model['converged'] else 'tidak'}"],
        ["FCM kalibrasi fungsi keanggotaan", f"c = {model['mf_clusters']}"],
        *[[f"Puncak {f.title()} (R / S / T)", " / ".join(_num(v) for v in p)] for f, p in peaks.items()],
        ["Basis aturan", f"{len(model['rules'])} aturan (3 x 3 x 3), implikasi min, agregasi max, centroid"],
        ["Batas level loyalitas", "20 / 40 / 60 / 80"],
    ], widths=[5 * cm, 11 * cm])]

    story += [Paragraph("3. Evaluasi model", h2), _table(
        [["Metrik", "Nilai", "Keterangan"]] +
        [[r.metric, _num(r.value, 4) if isinstance(r.value, (int, float)) else "-", Paragraph(r.note, small)]
         for r in metrics_frame(metrics).itertuples()],
        widths=[3.6 * cm, 2.4 * cm, 10 * cm], right=(1,))]

    seg = segment_summary(df, model["names"])
    story += [Paragraph("4. Segmen pelanggan", h2), _table(
        [["Segmen", "Pelanggan", "%", "Rata R", "Rata F", "Rata M", "% Omzet", "Skor"]] +
        [[r.segment, _num(r.customers, 0), _num(r.pct_customers), _num(r.mean_recency, 1),
          _num(r.mean_frequency), _num(r.mean_monetary), _num(r.pct_revenue), _num(r.mean_loyalty_score)]
         for r in seg.itertuples() if r.customers],
        widths=[2.8 * cm, 1.9 * cm, 1.4 * cm, 1.7 * cm, 1.6 * cm, 2.4 * cm, 1.9 * cm, 1.6 * cm],
        right=range(1, 8))]

    lv = level_summary(df)
    story += [Paragraph("5. Level loyalitas (Mamdani)", h2), _table(
        [["Level", "Pelanggan", "%"]] + [[r.level, _num(r.customers, 0), _num(r.pct_customers)]
                                         for r in lv.itertuples()], widths=[5 * cm, 3 * cm, 3 * cm],
        right=(1, 2))]

    story += [Paragraph("6. Rekomendasi tindakan per segmen", h2), _table(
        [["Segmen", "Tindakan utama"]] + [[r.segment, Paragraph(r.main_action, small)]
                                          for r in seg.itertuples() if r.customers],
        widths=[3.5 * cm, 12.5 * cm])]

    top = df.sort_values(["loyalty_score", "monetary"], ascending=False).head(10)
    story += [Paragraph("7. Sepuluh pelanggan dengan skor loyalitas tertinggi", h2), _table(
        [["Customer", "R", "F", "M", "Segmen", "Skor", "Level"]] +
        [[r.customer_id, _num(r.recency, 0), _num(r.frequency, 0), _num(r.monetary), r.segment,
          _num(r.loyalty_score), r.level] for r in top.itertuples()],
        widths=[2.2 * cm, 1.4 * cm, 1.4 * cm, 2.6 * cm, 2.8 * cm, 1.6 * cm, 2.6 * cm],
        right=(1, 2, 3, 5))]

    buf = BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.8 * cm,
                      bottomMargin=1.8 * cm, title="Laporan ORBIT").build(story)
    return buf.getvalue()