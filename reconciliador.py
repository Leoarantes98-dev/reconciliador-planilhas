"""
reconciliador.py
Compara sistema_interno.csv vs custodiante.csv e gera relatorio_reconciliacao.html.
"""

import webbrowser
import os
from datetime import datetime
from pathlib import Path

import pandas as pd

# ---------------------------------------------------------------------------
# Configuracao
# ---------------------------------------------------------------------------
ARQUIVO_INTERNO    = "sistema_interno.csv"
ARQUIVO_CUSTODIANTE = "custodiante.csv"
ARQUIVO_RELATORIO  = "relatorio_reconciliacao.html"

# Colunas numericas a comparar (tolerancia para ponto flutuante)
COLS_NUMERICAS = ["valor_total", "preco_unitario"]
COLS_INTEIRAS  = ["quantidade"]
COLS_TEXTO     = ["status"]
TOLERANCIA     = 0.005   # abaixo disso considera igual (meio centavo)

LABEL_TIPO = {
    "missing_interno":   "Faltando no Sistema Interno",
    "missing_custodia":  "Faltando no Custodiante",
    "valor_total":       "Valor Total divergente",
    "quantidade":        "Quantidade divergente",
    "preco_unitario":    "Preco Unitario divergente",
    "status":            "Status divergente",
}

COR_TIPO = {
    "missing_interno":  "#dc2626",  # vermelho escuro
    "missing_custodia": "#ea580c",  # laranja
    "valor_total":      "#7c3aed",  # roxo
    "quantidade":       "#0369a1",  # azul
    "preco_unitario":   "#0891b2",  # ciano
    "status":           "#d97706",  # ambar
}

ICONE_TIPO = {
    "missing_interno":  "&#9940;",
    "missing_custodia": "&#9940;",
    "valor_total":      "&#9776;",
    "quantidade":       "&#35;",
    "preco_unitario":   "&#36;",
    "status":           "&#9654;",
}

# ---------------------------------------------------------------------------
# 1. Carga de dados
# ---------------------------------------------------------------------------

def carregar(caminho: str) -> pd.DataFrame:
    df = pd.read_csv(caminho, dtype=str, encoding="utf-8")
    df.columns = df.columns.str.strip()
    for col in COLS_NUMERICAS + COLS_INTEIRAS:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


# ---------------------------------------------------------------------------
# 2. Reconciliacao
# ---------------------------------------------------------------------------

def reconciliar(interno: pd.DataFrame, custodia: pd.DataFrame) -> dict:
    ids_int = set(interno["id_operacao"])
    ids_cus = set(custodia["id_operacao"])

    divergencias = []   # lista de dicts com detalhes de cada divergencia

    # --- Operacoes faltando no custodiante ---
    for id_op in sorted(ids_int - ids_cus):
        row = interno[interno["id_operacao"] == id_op].iloc[0]
        divergencias.append({
            "tipo":        "missing_custodia",
            "id_operacao": id_op,
            "ativo":       row.get("ativo", ""),
            "fundo":       row.get("fundo", ""),
            "campo":       "-",
            "valor_interno":   "(presente)",
            "valor_custodia":  "(ausente)",
            "diferenca":   "-",
        })

    # --- Operacoes faltando no sistema interno ---
    for id_op in sorted(ids_cus - ids_int):
        row = custodia[custodia["id_operacao"] == id_op].iloc[0]
        divergencias.append({
            "tipo":        "missing_interno",
            "id_operacao": id_op,
            "ativo":       row.get("ativo", ""),
            "fundo":       row.get("fundo", ""),
            "campo":       "-",
            "valor_interno":   "(ausente)",
            "valor_custodia":  "(presente)",
            "diferenca":   "-",
        })

    # --- Comparacao campo a campo nas operacoes comuns ---
    ids_comuns = ids_int & ids_cus
    merged = interno[interno["id_operacao"].isin(ids_comuns)].merge(
        custodia[custodia["id_operacao"].isin(ids_comuns)],
        on="id_operacao",
        suffixes=("_int", "_cus"),
    )

    for _, row in merged.iterrows():
        id_op = row["id_operacao"]
        ativo = row.get("ativo_int", row.get("ativo", ""))
        fundo = row.get("fundo_int", row.get("fundo", ""))

        # Numericas com tolerancia
        for col in COLS_NUMERICAS:
            vi = row.get(f"{col}_int")
            vc = row.get(f"{col}_cus")
            if pd.notna(vi) and pd.notna(vc):
                diff = abs(float(vi) - float(vc))
                if diff > TOLERANCIA:
                    divergencias.append({
                        "tipo":        col,
                        "id_operacao": id_op,
                        "ativo":       ativo,
                        "fundo":       fundo,
                        "campo":       col,
                        "valor_interno":   f"{float(vi):,.2f}",
                        "valor_custodia":  f"{float(vc):,.2f}",
                        "diferenca":   f"{float(vc) - float(vi):+,.2f}",
                    })

        # Inteiras (sem tolerancia)
        for col in COLS_INTEIRAS:
            vi = row.get(f"{col}_int")
            vc = row.get(f"{col}_cus")
            if pd.notna(vi) and pd.notna(vc) and int(vi) != int(vc):
                divergencias.append({
                    "tipo":        col,
                    "id_operacao": id_op,
                    "ativo":       ativo,
                    "fundo":       fundo,
                    "campo":       col,
                    "valor_interno":   f"{int(vi):,}",
                    "valor_custodia":  f"{int(vc):,}",
                    "diferenca":   f"{int(vc) - int(vi):+,}",
                })

        # Texto
        for col in COLS_TEXTO:
            vi = str(row.get(f"{col}_int", "")).strip()
            vc = str(row.get(f"{col}_cus", "")).strip()
            if vi != vc:
                divergencias.append({
                    "tipo":        col,
                    "id_operacao": id_op,
                    "ativo":       ativo,
                    "fundo":       fundo,
                    "campo":       col,
                    "valor_interno":   vi,
                    "valor_custodia":  vc,
                    "diferenca":   "-",
                })

    # --- Operacoes que batem (sem nenhuma divergencia) ---
    ids_divergentes = {d["id_operacao"] for d in divergencias}
    ok_ids = ids_comuns - ids_divergentes
    ops_ok = interno[interno["id_operacao"].isin(ok_ids)].copy()

    # Contagem por tipo
    contagem = {}
    for tipo in LABEL_TIPO:
        contagem[tipo] = sum(1 for d in divergencias if d["tipo"] == tipo)

    return {
        "divergencias": divergencias,
        "ops_ok":       ops_ok,
        "ids_comuns":   ids_comuns,
        "ids_int":      ids_int,
        "ids_cus":      ids_cus,
        "contagem":     contagem,
    }


# ---------------------------------------------------------------------------
# 3. Geracao do HTML
# ---------------------------------------------------------------------------

def _badge(texto: str, cor: str) -> str:
    return (
        f'<span style="background:{cor};color:#fff;padding:2px 10px;'
        f'border-radius:12px;font-size:0.75rem;font-weight:600;'
        f'white-space:nowrap">{texto}</span>'
    )


def _linhas_divergencias(divergencias: list[dict]) -> str:
    if not divergencias:
        return '<tr><td colspan="7" style="text-align:center;color:#6b7280;padding:2rem">Nenhuma divergencia encontrada</td></tr>'

    html = []
    for d in divergencias:
        cor   = COR_TIPO.get(d["tipo"], "#6b7280")
        label = LABEL_TIPO.get(d["tipo"], d["tipo"])
        badge = _badge(label, cor)
        diff_cell = d["diferenca"]
        if diff_cell not in ("-", "") and diff_cell[0] in ("+", "-"):
            cor_diff = "#dc2626" if diff_cell[0] == "-" else "#ea580c"
            diff_cell = f'<span style="color:{cor_diff};font-weight:600">{diff_cell}</span>'
        html.append(
            f"<tr>"
            f'<td><code style="font-size:0.82rem">{d["id_operacao"]}</code></td>'
            f"<td>{d['ativo']}</td>"
            f"<td>{d['fundo']}</td>"
            f"<td>{badge}</td>"
            f'<td style="text-align:right">{d["valor_interno"]}</td>'
            f'<td style="text-align:right">{d["valor_custodia"]}</td>'
            f'<td style="text-align:right">{diff_cell}</td>'
            f"</tr>"
        )
    return "\n".join(html)


def _linhas_ok(ops_ok: pd.DataFrame) -> str:
    if ops_ok.empty:
        return '<tr><td colspan="8" style="text-align:center;color:#6b7280;padding:1rem">Nenhuma operacao sem divergencia</td></tr>'

    html = []
    for _, r in ops_ok.iterrows():
        html.append(
            f"<tr>"
            f'<td><code style="font-size:0.82rem">{r["id_operacao"]}</code></td>'
            f"<td>{r['data']}</td>"
            f"<td>{r['ativo']}</td>"
            f"<td>{r['tipo']}</td>"
            f'<td style="text-align:right">{int(r["quantidade"]):,}</td>'
            f'<td style="text-align:right">{float(r["preco_unitario"]):,.2f}</td>'
            f'<td style="text-align:right">{float(r["valor_total"]):,.2f}</td>'
            f"<td>{r['moeda']}</td>"
            f"</tr>"
        )
    return "\n".join(html)


def _cards_resumo(resultado: dict, total_int: int, total_cus: int) -> str:
    total_div = len(resultado["divergencias"])
    total_comuns = len(resultado["ids_comuns"])
    ops_ok = len(resultado["ops_ok"])
    pct_match = (ops_ok / total_int * 100) if total_int else 0

    def card(titulo, valor, sub, cor_borda, cor_valor="#111827"):
        return f"""
        <div style="background:#fff;border-radius:12px;padding:1.5rem 2rem;
                    border-left:5px solid {cor_borda};box-shadow:0 1px 6px rgba(0,0,0,.08);
                    min-width:160px;flex:1">
          <div style="font-size:0.78rem;color:#6b7280;font-weight:600;text-transform:uppercase;
                      letter-spacing:.05em;margin-bottom:.4rem">{titulo}</div>
          <div style="font-size:2rem;font-weight:700;color:{cor_valor};line-height:1">{valor}</div>
          <div style="font-size:0.8rem;color:#9ca3af;margin-top:.4rem">{sub}</div>
        </div>"""

    return (
        card("Sistema Interno", total_int, "operacoes carregadas", "#3b82f6") +
        card("Custodiante", total_cus, "operacoes carregadas", "#8b5cf6") +
        card("Comuns", total_comuns, "id_operacao em ambos", "#0891b2") +
        card("Sem Divergencia", ops_ok, f"{pct_match:.1f}% de match", "#16a34a", "#16a34a") +
        card("Divergencias", total_div, "encontradas no total", "#dc2626", "#dc2626")
    )


def _cards_tipo(contagem: dict) -> str:
    html = []
    for tipo, label in LABEL_TIPO.items():
        qtd = contagem.get(tipo, 0)
        cor = COR_TIPO[tipo]
        icone = ICONE_TIPO[tipo]
        html.append(f"""
        <div style="background:#fff;border-radius:10px;padding:1rem 1.25rem;
                    border-top:4px solid {cor};box-shadow:0 1px 4px rgba(0,0,0,.06);
                    display:flex;align-items:center;gap:1rem;min-width:200px;flex:1">
          <div style="font-size:1.5rem;color:{cor}">{icone}</div>
          <div>
            <div style="font-size:1.6rem;font-weight:700;color:{cor};line-height:1">{qtd}</div>
            <div style="font-size:0.75rem;color:#6b7280;margin-top:2px">{label}</div>
          </div>
        </div>""")
    return "\n".join(html)


def gerar_html(interno: pd.DataFrame, custodia: pd.DataFrame, resultado: dict) -> str:
    agora  = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
    total_div = len(resultado["divergencias"])
    total_int = len(interno)
    total_cus = len(custodia)
    ops_ok_count = len(resultado["ops_ok"])
    pct_match = (ops_ok_count / total_int * 100) if total_int else 0

    status_cor   = "#16a34a" if total_div == 0 else ("#d97706" if total_div <= 5 else "#dc2626")
    status_label = "APROVADO" if total_div == 0 else ("ATENCAO" if total_div <= 5 else "REPROVADO")

    cards_resumo = _cards_resumo(resultado, total_int, total_cus)
    cards_tipo   = _cards_tipo(resultado["contagem"])
    linhas_div   = _linhas_divergencias(resultado["divergencias"])
    linhas_ok    = _linhas_ok(resultado["ops_ok"])

    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Relatorio de Reconciliacao - {agora}</title>
  <style>
    *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
      background: #f1f5f9;
      color: #1e293b;
      font-size: 14px;
      line-height: 1.5;
    }}
    a {{ color: inherit; text-decoration: none; }}

    /* ---- HEADER ---- */
    .header {{
      background: linear-gradient(135deg, #0f172a 0%, #1e3a5f 100%);
      color: #fff;
      padding: 0;
    }}
    .header-inner {{
      max-width: 1400px;
      margin: 0 auto;
      padding: 1.75rem 2.5rem;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 1rem;
      flex-wrap: wrap;
    }}
    .header-brand {{
      display: flex;
      align-items: center;
      gap: 1rem;
    }}
    .header-logo {{
      width: 44px; height: 44px;
      background: linear-gradient(135deg, #3b82f6, #8b5cf6);
      border-radius: 10px;
      display: flex; align-items: center; justify-content: center;
      font-size: 1.4rem; font-weight: 900; color: #fff;
    }}
    .header-title {{ font-size: 1.35rem; font-weight: 700; letter-spacing: -.02em; }}
    .header-sub   {{ font-size: 0.78rem; color: #94a3b8; margin-top: 2px; }}
    .header-status {{
      display: flex; align-items: center; gap: .75rem;
    }}
    .status-pill {{
      background: {status_cor};
      padding: .4rem 1.1rem;
      border-radius: 999px;
      font-size: .8rem;
      font-weight: 700;
      letter-spacing: .06em;
      color: #fff;
    }}
    .header-meta {{
      text-align: right; font-size: .75rem; color: #94a3b8; line-height: 1.6;
    }}

    /* ---- LAYOUT ---- */
    .main {{
      max-width: 1400px;
      margin: 0 auto;
      padding: 2rem 2.5rem;
    }}

    /* ---- SECAO ---- */
    .section {{
      margin-bottom: 2.5rem;
    }}
    .section-title {{
      font-size: 1rem;
      font-weight: 700;
      color: #0f172a;
      margin-bottom: 1rem;
      display: flex;
      align-items: center;
      gap: .6rem;
    }}
    .section-title::before {{
      content: "";
      width: 4px; height: 1.1rem;
      background: #3b82f6;
      border-radius: 2px;
      flex-shrink: 0;
    }}

    /* ---- CARDS FLEX ---- */
    .cards-flex {{
      display: flex;
      flex-wrap: wrap;
      gap: 1rem;
    }}

    /* ---- TABELAS ---- */
    .table-wrap {{
      background: #fff;
      border-radius: 12px;
      box-shadow: 0 1px 6px rgba(0,0,0,.07);
      overflow: hidden;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
    }}
    thead tr {{
      background: #0f172a;
      color: #e2e8f0;
    }}
    thead th {{
      padding: .75rem 1rem;
      font-size: .72rem;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: .05em;
      white-space: nowrap;
    }}
    tbody tr {{
      border-bottom: 1px solid #f1f5f9;
      transition: background .12s;
    }}
    tbody tr:hover {{ background: #f8fafc; }}
    tbody td {{
      padding: .65rem 1rem;
      font-size: .82rem;
      color: #374151;
    }}

    /* ---- TABELA OK ---- */
    .table-ok thead tr {{ background: #064e3b; }}
    .table-ok tbody tr:hover {{ background: #f0fdf4; }}

    /* ---- CONTADOR SECAO ---- */
    .count-badge {{
      background: #e2e8f0;
      color: #475569;
      padding: 2px 10px;
      border-radius: 999px;
      font-size: .75rem;
      font-weight: 600;
    }}

    /* ---- FOOTER ---- */
    .footer {{
      background: #0f172a;
      color: #475569;
      text-align: center;
      font-size: .75rem;
      padding: 1.25rem 2rem;
      margin-top: 2rem;
    }}
    .footer span {{ color: #64748b; }}

    /* ---- COLLAPSIBLE ---- */
    details > summary {{
      cursor: pointer;
      list-style: none;
      user-select: none;
    }}
    details > summary::-webkit-details-marker {{ display: none; }}
    .summary-row {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: .85rem 1.25rem;
      background: #f8fafc;
      border-radius: 12px 12px 0 0;
      border: 1px solid #e2e8f0;
    }}
    details[open] .summary-row {{
      border-bottom: none;
      border-radius: 12px 12px 0 0;
    }}
    .summary-row .toggle-icon {{
      font-size: .75rem;
      color: #94a3b8;
      transition: transform .2s;
    }}
    details[open] .summary-row .toggle-icon {{
      transform: rotate(90deg);
    }}
    .details-body {{
      border: 1px solid #e2e8f0;
      border-top: none;
      border-radius: 0 0 12px 12px;
      overflow: hidden;
    }}
  </style>
</head>
<body>

<!-- ======================================================= HEADER -->
<header class="header">
  <div class="header-inner">
    <div class="header-brand">
      <div class="header-logo">R</div>
      <div>
        <div class="header-title">Relatorio de Reconciliacao</div>
        <div class="header-sub">Back-Office Financeiro &mdash; Comparativo Sistema Interno vs. Custodiante</div>
      </div>
    </div>
    <div class="header-status">
      <div class="header-meta">
        Gerado em<br><strong style="color:#e2e8f0">{agora}</strong>
      </div>
      <div class="status-pill">{status_label}</div>
    </div>
  </div>
</header>

<!-- ======================================================= MAIN -->
<main class="main">

  <!-- Resumo Executivo -->
  <section class="section">
    <div class="section-title">Resumo Executivo</div>
    <div class="cards-flex">
      {cards_resumo}
    </div>
  </section>

  <!-- Cards por tipo de divergencia -->
  <section class="section">
    <div class="section-title">
      Divergencias por Categoria
      <span class="count-badge">{total_div} total</span>
    </div>
    <div class="cards-flex">
      {cards_tipo}
    </div>
  </section>

  <!-- Tabela detalhada de divergencias -->
  <section class="section">
    <div class="section-title">
      Detalhamento das Divergencias
      <span class="count-badge">{total_div}</span>
    </div>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>ID Operacao</th>
            <th>Ativo</th>
            <th>Fundo</th>
            <th>Tipo de Divergencia</th>
            <th style="text-align:right">Valor Sistema Interno</th>
            <th style="text-align:right">Valor Custodiante</th>
            <th style="text-align:right">Diferenca</th>
          </tr>
        </thead>
        <tbody>
          {linhas_div}
        </tbody>
      </table>
    </div>
  </section>

  <!-- Operacoes sem divergencia (colapsavel) -->
  <section class="section">
    <details open>
      <summary>
        <div class="summary-row">
          <span style="font-size:.95rem;font-weight:700;color:#064e3b">
            &#10003;&nbsp; Operacoes sem Divergencia
            <span class="count-badge" style="background:#dcfce7;color:#166534;margin-left:.5rem">
              {ops_ok_count} operacoes &mdash; {pct_match:.1f}% de match
            </span>
          </span>
          <span class="toggle-icon">&#9658;</span>
        </div>
      </summary>
      <div class="details-body">
        <div class="table-wrap" style="border-radius:0;box-shadow:none">
          <table class="table-ok">
            <thead>
              <tr>
                <th>ID Operacao</th>
                <th>Data</th>
                <th>Ativo</th>
                <th>Tipo</th>
                <th style="text-align:right">Quantidade</th>
                <th style="text-align:right">Preco Unit.</th>
                <th style="text-align:right">Valor Total</th>
                <th>Moeda</th>
              </tr>
            </thead>
            <tbody>
              {linhas_ok}
            </tbody>
          </table>
        </div>
      </div>
    </details>
  </section>

</main>

<!-- ======================================================= FOOTER -->
<footer class="footer">
  <span>Relatorio gerado automaticamente em {agora}</span>
  &nbsp;&bull;&nbsp;
  <span>Sistema: <strong>sistema_interno.csv</strong> &nbsp;|&nbsp; Custodiante: <strong>custodiante.csv</strong></span>
  &nbsp;&bull;&nbsp;
  <span>{total_int} ops internas / {total_cus} ops custodiante / {total_div} divergencias encontradas</span>
</footer>

</body>
</html>"""


# ---------------------------------------------------------------------------
# 4. Main
# ---------------------------------------------------------------------------

def main() -> None:
    # --- Carrega ---
    print(f"Lendo {ARQUIVO_INTERNO} ...")
    interno = carregar(ARQUIVO_INTERNO)
    print(f"  {len(interno)} operacoes carregadas")

    print(f"Lendo {ARQUIVO_CUSTODIANTE} ...")
    custodia = carregar(ARQUIVO_CUSTODIANTE)
    print(f"  {len(custodia)} operacoes carregadas\n")

    # --- Reconcilia ---
    print("Reconciliando...")
    resultado = reconciliar(interno, custodia)

    total_div = len(resultado["divergencias"])
    ops_ok    = len(resultado["ops_ok"])

    print(f"  Operacoes comuns    : {len(resultado['ids_comuns'])}")
    print(f"  Sem divergencia     : {ops_ok}")
    print(f"  Total divergencias  : {total_div}\n")

    # --- Detalha divergencias no terminal ---
    if resultado["divergencias"]:
        print("-" * 68)
        print(f"{'ID Operacao':<18} {'Campo':<16} {'Interno':>16} {'Custodiante':>16}")
        print("-" * 68)
        for d in resultado["divergencias"]:
            campo = d["campo"] if d["campo"] != "-" else LABEL_TIPO[d["tipo"]]
            print(f"{d['id_operacao']:<18} {campo:<16} {d['valor_interno']:>16} {d['valor_custodia']:>16}")
        print("-" * 68)

    # --- Gera HTML ---
    print("\nGerando relatorio HTML...")
    html = gerar_html(interno, custodia, resultado)
    caminho = Path(ARQUIVO_RELATORIO).resolve()
    caminho.write_text(html, encoding="utf-8")
    print(f"  Salvo em: {caminho}\n")

    # --- Abre no navegador ---
    webbrowser.open(caminho.as_uri())
    print("Relatorio aberto no navegador.")


if __name__ == "__main__":
    main()
