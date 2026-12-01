from datetime import datetime, timedelta, timezone
import glob
import json
import os
import time
from logger_utils import ativar_logger
import pandas as pd
import requests

ativar_logger("steam_volume_vendas.txt")

DIRETORIO_SRC = os.path.dirname(os.path.abspath(__file__))
PASTA_RAIZ = os.path.dirname(DIRETORIO_SRC)
DIRETORIO_DADOS = os.path.join(PASTA_RAIZ, "dados", "raw")

PASTA_JSONS = DIRETORIO_DADOS
CAMINHO_CSV = os.path.join(
    PASTA_RAIZ, "dados", "processed", "tabela_comparativa_jogos.csv"
)
DIAS_BASELINE = 30
DIAS_CAUDA_POS_EPIC = 7
MAX_PAGINAS_REVIEWS = 150

PULAR_JA_PROCESSADOS = False  # Pula jogos que já finalizaram com status == "ok"
IGNORAR_INDISPONIVEIS_NA_EPOCA = (
    True  # Pula os ~10 casos onde teve_registro_na_epoca == False
)

PAUSA_ENTRE_PAGINAS = 1.2
PAUSA_ENTRE_JOGOS = 2.0

session = requests.Session()
session.headers.update({
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; x64) AppleWebKit/537.36"
        " (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
})


def carregar_mapa_datas_csv(caminho_csv):
  """Cria um dicionário {nome_jogo_lower: periodo_str} como fallback."""
  if not os.path.exists(caminho_csv):
    return {}
  df = pd.read_csv(caminho_csv)
  filtro = df["Data Aquisição Gratuita Epic"].notna()
  return {
      str(row["Jogo"]).strip().lower(): str(
          row["Data Aquisição Gratuita Epic"]
      ).strip()
      for _, row in df[filtro].iterrows()
  }


def json_eh_valido_para_analise(app_data):
  """Verifica se o JSON possui 'steam_price_during_epic_free' preenchido."""
  preco_epoca = app_data.get("steam_price_during_epic_free")
  if not isinstance(preco_epoca, dict) or not preco_epoca:
    return False

  if IGNORAR_INDISPONIVEIS_NA_EPOCA and preco_epoca.get(
      "teve_registro_na_epoca"
  ) is False:
    return False

  return True


def parse_periodo_epic(periodo_str):
  """Converte 'DD/MM/YYYY - DD/MM/YYYY' em timestamps UTC de início, fim e baseline."""
  inicio_str, fim_str = [p.strip() for p in periodo_str.split("-")]
  dt_inicio = datetime.strptime(inicio_str, "%d/%m/%Y").replace(
      hour=0, minute=0, second=0, tzinfo=timezone.utc
  )
  dt_fim = datetime.strptime(fim_str, "%d/%m/%Y").replace(
      hour=23, minute=59, second=59, tzinfo=timezone.utc
  )

  dt_base_inicio = dt_inicio - timedelta(days=DIAS_BASELINE)
  dt_epic_fim_cauda = dt_fim + timedelta(days=DIAS_CAUDA_POS_EPIC)

  return {
      "ts_base_inicio": int(dt_base_inicio.timestamp()),
      "ts_epic_inicio": int(dt_inicio.timestamp()),
      "ts_epic_fim_cauda": int(dt_epic_fim_cauda.timestamp()),
      "dias_janela_epic": (dt_epic_fim_cauda - dt_inicio).days + 1,
  }




def requisitar_pagina_reviews(url, params, max_tentativas=4):
    """
    Consulta a nova API oficial IUserReviewsService.GetAppReviews.
    A resposta não possui mais o campo 'success'.
    """

    for tentativa in range(1, max_tentativas + 1):
        try:
            resp = session.get(
                url,
                params=params,
                timeout=40
            )

            print(
                f"   🔎 HTTP {resp.status_code} | "
                f"Tamanho: {len(resp.content)} bytes | "
                f"Content-Type: {resp.headers.get('Content-Type', 'ausente')}"
            )

            if resp.status_code == 429:
                espera = min(30 * tentativa, 120)
                print(f"   ⏳ Rate limit. Aguardando {espera}s...")

                if tentativa < max_tentativas:
                    time.sleep(espera)
                    continue

                return None, "http_429_rate_limit"

            if resp.status_code != 200:
                print(f"   ⚠️ HTTP {resp.status_code}")

                if tentativa < max_tentativas:
                    time.sleep(15 * tentativa)
                    continue

                return None, f"http_{resp.status_code}"

            dados = resp.json()

            # Nova API retorna os dados dentro de "response"
            if not isinstance(dados, dict) or not isinstance(
                dados.get("response"), dict
            ):
                print("   ⚠️ Estrutura inesperada na resposta da Steam.")

                if tentativa < max_tentativas:
                    time.sleep(15 * tentativa)
                    continue

                return None, "resposta_json_invalida"

            return dados["response"], None

        except (ValueError, requests.RequestException) as e:
            espera = min(15 * tentativa, 60)

            print(f"   ⚠️ Erro na requisição: {e}")

            if tentativa < max_tentativas:
                time.sleep(espera)

    return None, "erro_requisicao_apos_retentativas"



def coletar_reviews_periodo(app_id, ts_inicio, ts_fim):
    """
    Coleta avaliações diretamente dentro de um intervalo de datas.
    Utiliza date_range_start e date_range_end da nova API Steam.
    """

    url = (
        "https://api.steampowered.com/"
        "IUserReviewsService/GetAppReviews/v1/"
    )

    cursor = "*"
    cursores_utilizados = set()
    total_reviews = 0
    paginas = 0

    for pagina in range(1, MAX_PAGINAS_REVIEWS + 1):

        params = {
            "input_json": json.dumps({
                "appid": int(app_id),
                "filter": 1,
                "languages": ["all"],
                "purchase_type": 0,
                "review_type": 0,
                "num_per_page": 100,
                "cursor": cursor,
                "date_range_start": int(ts_inicio),
                "date_range_end": int(ts_fim)
            })
        }

        dados, erro = requisitar_pagina_reviews(url, params)

        if erro:
            return {
                "sucesso": False,
                "erro": erro,
                "total_reviews": total_reviews,
                "paginas": paginas
            }

        reviews = dados.get("reviews", [])
        paginas += 1

        if not reviews:
            return {
                "sucesso": True,
                "total_reviews": total_reviews,
                "paginas": paginas
            }

        total_reviews += len(reviews)

        novo_cursor = dados.get("cursor")

        if not novo_cursor:
            return {
                "sucesso": False,
                "erro": "cursor_ausente",
                "total_reviews": total_reviews,
                "paginas": paginas
            }

        if novo_cursor in cursores_utilizados:
            return {
                "sucesso": False,
                "erro": "cursor_repetido",
                "total_reviews": total_reviews,
                "paginas": paginas
            }

        cursores_utilizados.add(novo_cursor)
        cursor = novo_cursor

        time.sleep(PAUSA_ENTRE_PAGINAS)

    return {
        "sucesso": False,
        "erro": "limite_paginacao_atingido",
        "total_reviews": total_reviews,
        "paginas": paginas
    }


def calcular_impacto_vendas_steam(app_id, periodo_str):
    """
    Compara a quantidade de avaliações de compradores Steam:
    - Baseline de 30 dias antes da gratuidade.
    - Período gratuito da Epic + 7 dias posteriores.
    """

    janelas = parse_periodo_epic(periodo_str)

    ts_base_inicio = janelas["ts_base_inicio"]
    ts_epic_inicio = janelas["ts_epic_inicio"]
    ts_epic_fim = janelas["ts_epic_fim_cauda"]
    dias_epic = janelas["dias_janela_epic"]

    print("   📥 Coletando avaliações do baseline...")

    resultado_base = coletar_reviews_periodo(
        app_id,
        ts_base_inicio,
        ts_epic_inicio - 1
    )

    if not resultado_base["sucesso"]:
        return {
            "status": resultado_base["erro"],
            "etapa": "baseline",
            "reviews_coletadas": resultado_base["total_reviews"]
        }

    reviews_baseline = resultado_base["total_reviews"]

    print(
        f"   ✅ Baseline: {reviews_baseline} avaliações "
        f"em {resultado_base['paginas']} páginas."
    )

    print("   📥 Coletando avaliações durante a promoção Epic...")

    resultado_epic = coletar_reviews_periodo(
        app_id,
        ts_epic_inicio,
        ts_epic_fim
    )

    if not resultado_epic["sucesso"]:
        return {
            "status": resultado_epic["erro"],
            "etapa": "periodo_epic",
            "reviews_coletadas": resultado_epic["total_reviews"]
        }

    reviews_janela_epic = resultado_epic["total_reviews"]

    print(
        f"   ✅ Período Epic: {reviews_janela_epic} avaliações "
        f"em {resultado_epic['paginas']} páginas."
    )

    # Médias diárias
    media_diaria_base = reviews_baseline / DIAS_BASELINE
    media_diaria_epic = reviews_janela_epic / dias_epic

    # Comparação percentual
    if media_diaria_base > 0:

        fator_aumento = round(
            media_diaria_epic / media_diaria_base, 2
        )

        variacao_pct = round(
            ((media_diaria_epic / media_diaria_base) - 1) * 100,
            1
        )

    else:
        fator_aumento = None
        variacao_pct = None

    # Critério de aumento expressivo
    houve_aumento = (
        reviews_janela_epic >= 3
        and fator_aumento is not None
        and fator_aumento >= 1.5
    )

    # Estimativa Boxleiter
    excedente_reviews = max(
        0.0,
        reviews_janela_epic - (media_diaria_base * dias_epic)
    )

    estimativa_copias_extras = round(excedente_reviews * 30)

    return {
        "status": "ok",
        "houve_aumento_vendas": houve_aumento,
        "variacao_percentual": variacao_pct,
        "fator_multiplicador": fator_aumento,

        "reviews_compradores_baseline_30d": reviews_baseline,
        "reviews_compradores_janela_epic": reviews_janela_epic,

        "media_diaria_reviews_baseline": round(media_diaria_base, 3),
        "media_diaria_reviews_epic": round(media_diaria_epic, 3),

        "dias_analisados_epic_com_cauda": dias_epic,

        "estimativa_vendas_extras_boxleiter": (
            estimativa_copias_extras
        ),

        "paginas_baseline": resultado_base["paginas"],
        "paginas_epic": resultado_epic["paginas"]
    }



# ==================== FILTRAGEM E EXECUÇÃO NOS JSONS VÁLIDOS ====================
mapa_csv = carregar_mapa_datas_csv(CAMINHO_CSV)
todos_jsons = sorted(
    glob.glob(os.path.join(PASTA_JSONS, "steam_gratis_*.json"))
)

jsons_validos = []
for caminho_json in todos_jsons:
  try:
    with open(caminho_json, "r", encoding="utf-8") as f:
      conteudo = json.load(f)
    chave_app = next(iter(conteudo.keys()))
    app_data = conteudo.get(chave_app, {}).get("data", {})
    if json_eh_valido_para_analise(app_data):
      jsons_validos.append(caminho_json)
  except Exception:
    continue

print(
    f"📂 Encontrados {len(todos_jsons)} JSONs no total -> "
    f"{len(jsons_validos)} válidos (com 'steam_price_during_epic_free' preenchido)."
)

for idx, caminho_json in enumerate(jsons_validos, start=1):
  with open(caminho_json, "r", encoding="utf-8") as f:
    conteudo = json.load(f)

  chave_app = next(iter(conteudo.keys()))
  app_data = conteudo.get(chave_app, {}).get("data", {})
  nome_jogo = app_data.get("name", f"AppID {chave_app}")

  # Pula arquivos que já foram processados com sucesso anteriormente
  impacto_salvo = app_data.get("steam_sales_impact_during_epic")
  if (
      PULAR_JA_PROCESSADOS
      and isinstance(impacto_salvo, dict)
      and impacto_salvo.get("status") == "ok"
  ):
    print(
        f"[{idx}/{len(jsons_validos)}] ⏭️  {nome_jogo}: já processado"
        " anteriormente."
    )
    continue

  periodo_epic = app_data.get("epic_free_period") or mapa_csv.get(
      nome_jogo.lower()
  )

  if not periodo_epic:
    print(
        f"[{idx}/{len(jsons_validos)}] ⏭️  {nome_jogo}: sem período da Epic"
        " registrado."
    )
    continue

  print(
      f"[{idx}/{len(jsons_validos)}] 📊 Analisando {nome_jogo} (AppID"
      f" {chave_app} | Epic: {periodo_epic})..."
  )

  resultado_vendas = calcular_impacto_vendas_steam(chave_app, periodo_epic)

  app_data["epic_free_period"] = periodo_epic
  app_data["steam_sales_impact_during_epic"] = resultado_vendas

  with open(caminho_json, "w", encoding="utf-8") as f:
    json.dump(conteudo, f, ensure_ascii=False, indent=4)

  if resultado_vendas.get("status") == "ok":

    variacao = resultado_vendas.get("variacao_percentual")
    if variacao is not None:
        sinal = "+" if variacao >= 0 else ""
        variacao_formatada = f"{sinal}{variacao:.1f}%"
    else:
        variacao_formatada = "Indisponível"
    print(
        f"   ✅ Variação: {variacao_formatada} "
        f"(Aumento expressivo: {resultado_vendas['houve_aumento_vendas']})"
    ) 
  else:
    print(f"   ⚠️  {resultado_vendas.get('status')}")

  time.sleep(PAUSA_ENTRE_JOGOS)