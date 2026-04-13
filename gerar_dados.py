"""
gerar_dados.py
Gera dois CSVs de back-office financeiro para testes de reconciliação:
  - sistema_interno.csv  : 50 operacoes (fonte verdadeira)
  - custodiante.csv      : mesmas operacoes com 8 divergencias propositais
"""

import csv
import copy
import random
from datetime import datetime, timedelta

# ---------------------------------------------------------------------------
# Configuração
# ---------------------------------------------------------------------------
SEED = 2026
random.seed(SEED)

ATIVOS_BRL = ['PETR4', 'VALE3', 'ITUB4', 'BBDC4', 'ABEV3', 'WEGE3', 'RENT3', 'BBAS3']
ATIVOS_USD = ['AAPL', 'MSFT', 'GOOGL', 'AMZN', 'TSLA']

# Preços de referencia realistas (jan–mar 2026)
PRECO_REF = {
    # Acoes BR (BRL)
    'PETR4': 38.42, 'VALE3': 61.18, 'ITUB4': 35.87, 'BBDC4': 15.34,
    'ABEV3': 12.95, 'WEGE3': 48.20, 'RENT3': 52.65, 'BBAS3': 27.80,
    # Acoes US (USD)
    'AAPL': 172.50, 'MSFT': 382.10, 'GOOGL': 174.90, 'AMZN': 188.40, 'TSLA': 176.30,
}

MOEDA_ATIVO = {a: 'BRL' for a in ATIVOS_BRL} | {a: 'USD' for a in ATIVOS_USD}

CONTRAPARTES = ['BTG PACTUAL', 'XP INVESTIMENTOS', 'MORGAN STANLEY', 'GOLDMAN SACHS']
FUNDOS       = ['WHG Global Long Biased', 'WHG RF Dinâmico', 'WHGR11']
CAMPOS_CSV   = [
    'id_operacao', 'data', 'tipo', 'ativo',
    'quantidade', 'preco_unitario', 'valor_total',
    'moeda', 'status', 'contraparte', 'fundo',
]

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _data_util_aleatoria(inicio: datetime, fim: datetime) -> str:
    """Retorna uma data útil (seg–sex) aleatória no intervalo, formato DD/MM/YYYY."""
    delta = (fim - inicio).days
    while True:
        d = inicio + timedelta(days=random.randint(0, delta))
        if d.weekday() < 5:          # 0=seg … 4=sex
            return d.strftime('%d/%m/%Y')


def _quantidade(ativo: str) -> int:
    """Quantidade realista: acoes BR em lotes de 100; EUA em unidades menores."""
    if MOEDA_ATIVO[ativo] == 'BRL':
        return random.randint(1, 100) * 100   # 100 a 10 000
    else:
        return random.randint(1, 50) * 10     # 10 a 500


def _preco(ativo: str) -> float:
    """Preço base ± variação de até ±4 %."""
    base = PRECO_REF[ativo]
    return round(base * (1 + random.uniform(-0.04, 0.04)), 2)

# ---------------------------------------------------------------------------
# Geracao das 50 operacoes base
# ---------------------------------------------------------------------------

def gerar_operacoes(n: int = 50) -> list[dict]:
    todos_ativos = ATIVOS_BRL + ATIVOS_USD
    inicio = datetime(2026, 1, 2)
    fim    = datetime(2026, 3, 31)
    ops = []

    for i in range(1, n + 1):
        ativo        = random.choice(todos_ativos)
        quantidade   = _quantidade(ativo)
        preco        = _preco(ativo)
        valor_total  = round(quantidade * preco, 2)
        status       = 'LIQUIDADO' if random.random() < 0.75 else 'PENDENTE'

        ops.append({
            'id_operacao'  : f'OP-2026-{i:05d}',
            'data'         : _data_util_aleatoria(inicio, fim),
            'tipo'         : random.choice(['COMPRA', 'VENDA']),
            'ativo'        : ativo,
            'quantidade'   : quantidade,
            'preco_unitario': preco,
            'valor_total'  : valor_total,
            'moeda'        : MOEDA_ATIVO[ativo],
            'status'       : status,
            'contraparte'  : random.choice(CONTRAPARTES),
            'fundo'        : random.choice(FUNDOS),
        })

    return ops

# ---------------------------------------------------------------------------
# Introdução das divergencias no custodiante
# ---------------------------------------------------------------------------

def aplicar_divergencias(ops: list[dict]) -> tuple[list[dict], list[str]]:
    """
    Copia as operacoes e introduz exatamente 8 divergencias:
      - 3 × valor_total diferente (erro de arredondamento)
      - 2 × quantidade diferente
      - 2 × operacoes faltando
      - 1 × status diferente
      - 1 × preco_unitario diferente
    Retorna (lista_modificada, log_de_divergencias).
    """
    custodiante = copy.deepcopy(ops)
    log = []

    # Sorteia 9 índices distintos (7 serão modificados + 2 removidos)
    pool = random.sample(range(len(ops)), 9)
    idx_valor_total = pool[0:3]
    idx_quantidade  = pool[3:5]
    idx_status      = pool[5]
    idx_preco       = pool[6]
    idx_faltantes   = pool[7:9]   # serão removidos

    # --- 3 × valor_total com erro de arredondamento ---
    erros_arredondamento = [0.01, -0.01, 0.02]
    for i, idx in enumerate(idx_valor_total):
        original = custodiante[idx]['valor_total']
        novo     = round(original + erros_arredondamento[i], 2)
        custodiante[idx]['valor_total'] = novo
        log.append(
            f"[VALOR_TOTAL ] {ops[idx]['id_operacao']}: "
            f"{original:>12.2f}  ->  {novo:>12.2f}  "
            f"(diff {erros_arredondamento[i]:+.2f})"
        )

    # --- 2 × quantidade diferente ---
    deltas_qtd = [100, -200]
    for i, idx in enumerate(idx_quantidade):
        original = custodiante[idx]['quantidade']
        novo     = max(100, original + deltas_qtd[i])
        custodiante[idx]['quantidade'] = novo
        log.append(
            f"[QUANTIDADE  ] {ops[idx]['id_operacao']}: "
            f"{original:>8}  ->  {novo:>8}  (diff {deltas_qtd[i]:+d})"
        )

    # --- 1 × status diferente ---
    original_status = custodiante[idx_status]['status']
    novo_status     = 'PENDENTE' if original_status == 'LIQUIDADO' else 'LIQUIDADO'
    custodiante[idx_status]['status'] = novo_status
    log.append(
        f"[STATUS      ] {ops[idx_status]['id_operacao']}: "
        f"{original_status}  ->  {novo_status}"
    )

    # --- 1 × preco_unitario diferente ---
    original_preco = custodiante[idx_preco]['preco_unitario']
    delta_preco    = 0.50 if MOEDA_ATIVO[ops[idx_preco]['ativo']] == 'BRL' else 1.00
    novo_preco     = round(original_preco + delta_preco, 2)
    custodiante[idx_preco]['preco_unitario'] = novo_preco
    log.append(
        f"[PRECO_UNIT. ] {ops[idx_preco]['id_operacao']}: "
        f"{original_preco:>10.2f}  ->  {novo_preco:>10.2f}  (diff +{delta_preco:.2f})"
    )

    # --- 2 × operacoes faltando (remover do custodiante) ---
    # Remover do maior índice para o menor para não deslocar posicoes
    ids_faltantes = [ops[idx]['id_operacao'] for idx in idx_faltantes]
    for idx in sorted(idx_faltantes, reverse=True):
        custodiante.pop(idx)
    for id_op in ids_faltantes:
        log.append(f"[FALTANDO    ] {id_op}: presente no sistema interno, AUSENTE no custodiante")

    return custodiante, log

# ---------------------------------------------------------------------------
# I/O
# ---------------------------------------------------------------------------

def salvar_csv(ops: list[dict], caminho: str) -> None:
    with open(caminho, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=CAMPOS_CSV)
        writer.writeheader()
        writer.writerows(ops)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    print("Gerando operacoes base...")
    ops = gerar_operacoes(50)

    salvar_csv(ops, 'sistema_interno.csv')
    print(f"  sistema_interno.csv  : {len(ops)} operacoes")

    custodiante, log = aplicar_divergencias(ops)
    salvar_csv(custodiante, 'custodiante.csv')
    print(f"  custodiante.csv      : {len(custodiante)} operacoes  ({len(ops) - len(custodiante)} removidas)\n")

    print("=" * 65)
    print(" DIVERGENCIAS PROPOSITAIS INTRODUZIDAS")
    print("=" * 65)
    for linha in log:
        print(f"  {linha}")
    print("=" * 65)
    print(f"  Total: {len(log)} divergencias\n")
    print("Arquivos gerados com sucesso.")


if __name__ == '__main__':
    main()
