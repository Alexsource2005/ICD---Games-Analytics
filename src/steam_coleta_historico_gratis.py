from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import time
from logger_utils import ativar_logger
import pandas as pd
import requests

ativar_logger("Steam_epoca_epic_gratuita.txt")

DIRETORIO_SRC = os.path.dirname(os.path.abspath(__file__))
PASTA_RAIZ = os.path.dirname(DIRETORIO_SRC)
DIRETORIO_SAIDA = os.path.join(PASTA_RAIZ, "dados", "raw")

# Configurações principais
ITAD_API_KEY = os.getenv(
    "ITAD_API_KEY", "4272029f8f5f530a34fc1eb693ca81aa1e87858d"
)
STEAM_SHOP_ID = 61
CAMINHO_CSV = Path(PASTA_RAIZ) / "dados" / "processed" / "tabela_comparativa_jogos.csv"

os.makedirs(DIRETORIO_SAIDA, exist_ok=True)

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; x64) AppleWebKit/537.36"
}

MESES = {
    "janeiro": 1, "jan": 1, "january": 1,
    "fevereiro": 2, "fev": 2, "february": 2, "feb": 2,
    "março": 3, "marco": 3, "mar": 3, "march": 3,
    "abril": 4, "abr": 4, "april": 4,
    "maio": 5, "mai": 5, "may": 5,
    "junho": 6, "jun": 6, "june": 6,
    "julho": 7, "jul": 7, "july": 7,
    "agosto": 8, "ago": 8, "august": 8, "aug": 8,
    "setembro": 9, "set": 9, "september": 9, "sep": 9,
    "outubro": 10, "out": 10, "october": 10, "oct": 10,
    "novembro": 11, "nov": 11, "november": 11,
    "dezembro": 12, "dez": 12, "december": 12, "dec": 12,
}


def limpar_nome_jogo(nome):
  """Remove símbolos de marca registrada e caracteres especiais."""
  nome_limpo = re.sub(r"[™®©]", "", nome)
  nome_limpo = re.sub(r"[^\w\s\-\']", "", nome_limpo)
  return nome_limpo.strip()


def normalizar_chave_dedup(nome, periodo_str):
  """Gera uma chave única (nome normalizado + período) para evitar coletas repetidas."""
  nome_norm = re.sub(r"[™®©]", "", str(nome))
  nome_norm = re.sub(r"[^\w\s]", "", nome_norm).lower().strip()
  nome_norm = re.sub(r"\s+", " ", nome_norm)
  return (nome_norm, periodo_str.strip())


def padronizar_data_acquisicao(texto_data):
  """Garante a formatação dd/mm/aaaa - dd/mm/aaaa a partir dos JSONs da Epic."""
  if not texto_data or not isinstance(texto_data, str):
    return None

  texto = texto_data.strip()
  if not texto or texto.lower() in ["desconhecida", "n/a", "none", "null"]:
    return None

  if re.fullmatch(r"\d{2}/\d{2}/\d{4}\s*-\s*\d{2}/\d{2}/\d{4}", texto):
    return re.sub(r"\s*-\s*", " - ", texto)

  texto_lower = texto.lower()
  anos = re.findall(r"\b(20\d{2})\b", texto_lower)
  ano_base = anos[0] if anos else "2020"

  datas_completas = re.findall(
      r"\b(\d{1,2})[\/\.-](\d{1,2})[\/\.-](\d{2,4})\b", texto_lower
  )
  if len(datas_completas) == 2:
    d1, m1, y1 = datas_completas[0]
    d2, m2, y2 = datas_completas[1]
    y1 = f"20{y1}" if len(y1) == 2 else y1
    y2 = f"20{y2}" if len(y2) == 2 else y2
    return (
        f"{int(d1):02d}/{int(m1):02d}/{y1} - {int(d2):02d}/{int(m2):02d}/{y2}"
    )

  m_range_num = re.search(
      r"\b(\d{1,2})(?:[\/\.-](\d{1,2}))?\s*(?:a|-|–|à|até)\s*(\d{1,2})[\/\.-](\d{1,2})(?:[\/\.-](\d{2,4}))?\b",
      texto_lower,
  )
  if m_range_num:
    dia_ini, mes_ini, dia_fim, mes_fim, ano_str = m_range_num.groups()
    ano = (
        f"20{ano_str}"
        if ano_str and len(ano_str) == 2
        else (ano_str or ano_base)
    )
    m_ini = int(mes_ini) if mes_ini else int(mes_fim)
    m_fim = int(mes_fim)
    ano_fim = str(int(ano) + 1) if m_ini == 12 and m_fim == 1 else ano
    return (
        f"{int(dia_ini):02d}/{m_ini:02d}/{ano} -"
        f" {int(dia_fim):02d}/{m_fim:02d}/{ano_fim}"
    )

  m_mes_primeiro = re.search(
      r"([a-zç]+)\s*(\d{1,2})\s*[-–aà]\s*(?:([a-zç]+)\s*)?(\d{1,2})(?:[,\s]+(20\d{2}))?",
      texto_lower,
  )
  if m_mes_primeiro and m_mes_primeiro.group(1) in MESES:
    m1 = MESES[m_mes_primeiro.group(1)]
    d1 = int(m_mes_primeiro.group(2))
    m2_str = m_mes_primeiro.group(3)
    m2 = MESES[m2_str] if m2_str and m2_str in MESES else m1
    d2 = int(m_mes_primeiro.group(4))
    ano = m_mes_primeiro.group(5) or ano_base
    ano_fim = str(int(ano) + 1) if m1 == 12 and m2 == 1 else ano
    return f"{d1:02d}/{m1:02d}/{ano} - {d2:02d}/{m2:02d}/{ano_fim}"

  if len(datas_completas) == 1:
    d, m, y = datas_completas[0]
    y = f"20{y}" if len(y) == 2 else y
    return f"{int(d):02d}/{int(m):02d}/{y} - {int(d):02d}/{int(m):02d}/{y}"

  return None


def parse_intervalo_datas(periodo_str):
  """Converte 'DD/MM/YYYY - DD/MM/YYYY' em objetos datetime UTC de início e fim."""
  if not periodo_str or "-" not in periodo_str:
    return None, None
  try:
    inicio_str, fim_str = [p.strip() for p in periodo_str.split("-")]
    dt_inicio = datetime.strptime(inicio_str, "%d/%m/%Y").replace(
        hour=0, minute=0, second=0, tzinfo=timezone.utc
    )
    dt_fim = datetime.strptime(fim_str, "%d/%m/%Y").replace(
        hour=23, minute=59, second=59, tzinfo=timezone.utc
    )
    return dt_inicio, dt_fim
  except ValueError:
    return None, None


def extrair_nome_epic_json(data):
  """Extrai o título do jogo suportando os formatos de JSON da Epic."""
  nome = (
      data.get("title")
      or data.get("appName")
      or data.get("productName")
      or data.get("_title")
  )
  if not nome and "pages" in data and isinstance(data["pages"], list):
    for page in data["pages"]:
      if isinstance(page, dict):
        nome = page.get("data", {}).get("about", {}).get("title")
        if nome:
          break
  return str(nome).strip() if nome else None


def carregar_periodos_epic_csv(caminho_csv=CAMINHO_CSV):
  """Lê o CSV e retorna os jogos gratuitos na Epic disponíveis na Steam."""
  if not os.path.exists(caminho_csv):
    print(f"⚠️ CSV não encontrado em {caminho_csv}. Seguindo apenas com os JSONs.")
    return []

  df = pd.read_csv(caminho_csv)
  filtro = df["Data Aquisição Gratuita Epic"].notna() & (
      df["Disponível na Steam"] == "Sim"
  )
  jogos = []

  for _, row in df[filtro].iterrows():
    periodo = padronizar_data_acquisicao(
        str(row["Data Aquisição Gratuita Epic"]).strip()
    )
    dt_inicio, dt_fim = parse_intervalo_datas(periodo)
    if dt_inicio and dt_fim:
      jogos.append({
          "nome": str(row["Jogo"]).strip(),
          "periodo_str": periodo,
          "inicio": dt_inicio,
          "fim": dt_fim,
          "origem": "CSV",
      })
  return jogos


def carregar_periodos_epic_jsons(diretorio_raw=DIRETORIO_SAIDA):
  """Lê diretamente os arquivos JSON 'epic_gratis*' da pasta raw."""
  if not os.path.exists(diretorio_raw):
    return []

  jogos = []
  for arquivo in sorted(os.listdir(diretorio_raw)):
    if not (
        arquivo.startswith("epic_")
        and "gratis" in arquivo
        and arquivo.endswith(".json")
    ):
      continue

    caminho = os.path.join(diretorio_raw, arquivo)
    try:
      with open(caminho, "r", encoding="utf-8") as f:
        data = json.load(f)
    except Exception as e:
      print(f"⚠️ Erro ao ler {arquivo}: {e}")
      continue

    if not isinstance(data, dict):
      continue

    # Ignora DLCs, demos e extras já marcados na estrutura da Epic
    offer_type = str(data.get("offerType", "")).upper()
    if offer_type in [
        "DLC",
        "ADD_ON",
        "DIGITAL_EXTRA",
        "AUDIOTRACK",
        "DEMO",
        "UNCONFIGURED",
    ]:
      continue

    nome = extrair_nome_epic_json(data)
    raw_gratis = data.get("data_aquisicao_gratis")
    periodo = padronizar_data_acquisicao(raw_gratis)
    dt_inicio, dt_fim = parse_intervalo_datas(periodo)

    if nome and dt_inicio and dt_fim:
      jogos.append({
          "nome": nome,
          "periodo_str": periodo,
          "inicio": dt_inicio,
          "fim": dt_fim,
          "origem": arquivo,
      })

  return jogos


def carregar_todos_periodos_epic(caminho_csv=CAMINHO_CSV, diretorio_raw=DIRETORIO_SAIDA):
  """Unifica os jogos do CSV e dos JSONs 'epic_gratis' sem duplicatas."""
  lista_csv = carregar_periodos_epic_csv(caminho_csv)
  lista_jsons = carregar_periodos_epic_jsons(diretorio_raw)

  unificados = []
  vistos = set()

  for item in lista_csv + lista_jsons:
    chave = normalizar_chave_dedup(item["nome"], item["periodo_str"])
    if chave[0] and chave not in vistos:
      vistos.add(chave)
      unificados.append(item)

  print(
      f"📊 Fontes carregadas: {len(lista_csv)} registros do CSV + "
      f"{len(lista_jsons)} registros dos JSONs 'epic_gratis' -> "
      f"{len(unificados)} jogos únicos para pesquisar."
  )
  return unificados


def buscar_appid_steam(nome):
  """Busca o AppID e o nome oficial do jogo na loja da Steam."""
  search_url = "https://store.steampowered.com/api/storesearch/"
  params = {"term": nome, "l": "portuguese", "cc": "BR"}

  try:
    response = requests.get(
        search_url, params=params, headers=headers, timeout=15
    )
    if response.status_code == 200:
      data = response.json()
      items = data.get("items", [])

      if items:
        palavras_orig = set(nome.lower().split())
        nums_orig = re.findall(r"\d+", nome)

        for item in items[:5]:
          titulo_item = item.get("name", "").lower()
          palavras_item = set(titulo_item.split())
          nums_item = re.findall(r"\d+", titulo_item)

          if nums_orig != nums_item:
            continue

          intersecao = palavras_orig.intersection(palavras_item)
          if len(intersecao) >= max(1, len(palavras_orig) - 1):
            return item["id"], item["name"]

  except Exception as e:
    print(f"Erro durante a busca do AppID: {e}")
  return None, None


def buscar_detalhes(app_id, max_tentativas=3):
  """Busca os detalhes do jogo na Steam lidando com Rate Limits."""
  url_details = f"https://store.steampowered.com/api/appdetails?appids={app_id}&cc=br&l=portuguese"

  for tentativa in range(1, max_tentativas + 1):
    try:
      resp = requests.get(url_details, headers=headers, timeout=15)

      if resp.status_code == 429:
        espera = tentativa * 10
        print(
            f"[Detalhes] Limite de requisições atingido. Aguardando {espera}s..."
        )
        time.sleep(espera)
        continue

      if resp.status_code == 200:
        dados = resp.json()
        if isinstance(dados, dict):
          return dados

    except Exception:
      if tentativa < max_tentativas:
        time.sleep(tentativa * 3)

  return None


def buscar_reviews(app_id, max_tentativas=3):
  """Busca o resumo das avaliações pelo endpoint da Steam."""
  url_reviews = (
      "https://api.steampowered.com/IUserReviewsService/GetAppReviews/v1/"
  )

  params = {
      "input_json": json.dumps({
          "appid": int(app_id),
          "filter": 0,
          "language": "all",
          "review_type": 0,
          "purchase_type": 1,
          "num_per_page": 1,
      })
  }

  for tentativa in range(1, max_tentativas + 1):
    try:
      resposta_reviews = requests.get(url_reviews, params=params, timeout=20)

      if resposta_reviews.status_code == 429:
        espera = tentativa * 10
        print(f"[Reviews] Limite de requisições. Aguardando {espera}s...")
        time.sleep(espera)
        continue

      resposta_reviews.raise_for_status()
      dados_reviews = resposta_reviews.json()

      if isinstance(dados_reviews, dict) and "response" in dados_reviews:
        dados_reviews = dados_reviews["response"]

      if not isinstance(dados_reviews, dict):
        raise ValueError("Formato JSON inesperado")

      if "query_summary" not in dados_reviews:
        print(f"[Reviews] Resposta sem query_summary para o jogo {app_id}.")
        return None

      return dados_reviews

    except (requests.RequestException, json.JSONDecodeError, ValueError) as e:
      print(f"[Reviews] Tentativa {tentativa}/{max_tentativas} falhou: {e}")
      if tentativa < max_tentativas:
        time.sleep(tentativa * 3)

  return None


def buscar_tags_steamspy(app_id, max_tentativas=3):
  """Busca as tags da comunidade no SteamSpy."""
  url = f"https://steamspy.com/api.php?request=appdetails&appid={app_id}"

  for tentativa in range(1, max_tentativas + 1):
    try:
      resp = requests.get(url, headers=headers, timeout=10)
      if resp.status_code == 200:
        dados = resp.json()
        tags_dict = dados.get("tags", {})
        if isinstance(tags_dict, dict):
          return list(tags_dict.keys())
    except Exception:
      if tentativa < max_tentativas:
        time.sleep(2)

  return []


def buscar_itad_id(app_id):
  """Converte o AppID da Steam para o UUID interno do IsThereAnyDeal."""
  url = f"https://api.isthereanydeal.com/lookup/id/shop/{STEAM_SHOP_ID}/v1"
  chave_steam = f"app/{app_id}"

  try:
    resp = requests.post(
        url, params={"key": ITAD_API_KEY}, json=[chave_steam], timeout=15
    )
    if resp.status_code == 200:
      return resp.json().get(chave_steam)
  except Exception as e:
    print(f"[ITAD] Erro ao buscar UUID para AppID {app_id}: {e}")
  return None


def verificar_desconto_steam_na_epoca(app_id, dt_inicio, dt_fim):
  """Consulta o histórico de preços da Steam (BR) e verifica se houve desconto

  durante a janela em que o jogo esteve grátis na Epic.
  """
  itad_id = buscar_itad_id(app_id)
  if not itad_id:
    return None

  url = "https://api.isthereanydeal.com/games/history/v2"
  params = {
      "key": ITAD_API_KEY,
      "id": itad_id,
      "country": "BR",
      "shops": STEAM_SHOP_ID,
      "since": "2018-12-01T00:00:00Z",
  }

  try:
    resp = requests.get(url, params=params, timeout=15)
    if resp.status_code == 429:
      print("[ITAD] Limite de requisições atingido. Aguardando 10s...")
      time.sleep(10)
      resp = requests.get(url, params=params, timeout=15)

    if resp.status_code != 200:
      return None

    historico = resp.json()
  except Exception as e:
    print(f"[ITAD] Erro ao consultar histórico de preços: {e}")
    return None

  if not historico:
    return None

  eventos = []
  for item in historico:
    ts = datetime.fromisoformat(item["timestamp"].replace("Z", "+00:00"))
    deal = item.get("deal", {})
    eventos.append({
        "timestamp": ts,
        "preco": deal.get("price", {}).get("amount"),
        "preco_cheio": deal.get("regular", {}).get("amount"),
        "moeda": deal.get("price", {}).get("currency", "BRL"),
        "desconto_pct": deal.get("cut", 0),
    })

  eventos.sort(key=lambda x: x["timestamp"])

  anteriores = [e for e in eventos if e["timestamp"] <= dt_inicio]
  durante = [e for e in eventos if dt_inicio < e["timestamp"] <= dt_fim]

  estados_na_janela = []
  if anteriores:
    estados_na_janela.append(anteriores[-1])
  estados_na_janela.extend(durante)

  if not estados_na_janela:
    return {
        "teve_registro_na_epoca": False,
        "motivo": (
            "Jogo ainda não estava catalogado/lançado na Steam nessa data"
        ),
    }

  melhor_oferta = max(estados_na_janela, key=lambda x: x["desconto_pct"])

  return {
      "teve_registro_na_epoca": True,
      "estava_em_promocao_steam": melhor_oferta["desconto_pct"] > 0,
      "desconto_steam_pct": melhor_oferta["desconto_pct"],
      "preco_steam_epoca": melhor_oferta["preco"],
      "preco_regular_epoca": melhor_oferta["preco_cheio"],
      "moeda": melhor_oferta["moeda"],
      "data_registro_preco": melhor_oferta["timestamp"].strftime("%Y-%m-%d"),
  }


# ==================== LOOP PRINCIPAL ====================
jogos_epic = carregar_todos_periodos_epic(CAMINHO_CSV, DIRETORIO_SAIDA)
print(
    f"🔍 Iniciando verificação de {len(jogos_epic)} jogos na Steam e ITAD."
)

for indice, item in enumerate(jogos_epic, start=1):
  nome_original = item["nome"]
  periodo_epic = item["periodo_str"]
  origem_dado = item["origem"]
  print(
      f"\n[{indice}/{len(jogos_epic)}] Pesquisando: {nome_original} "
      f"(Grátis na Epic: {periodo_epic} | Fonte: {origem_dado})"
  )

  # Tenta buscar pelo nome exato; se não achar, tenta com o nome limpo
  app_id, nome_encontrado = buscar_appid_steam(nome_original)
  if not app_id:
    nome_limpo = limpar_nome_jogo(nome_original)
    if nome_limpo != nome_original:
      app_id, nome_encontrado = buscar_appid_steam(nome_limpo)

  if app_id:
    chave_app = str(app_id)
    detalhes_json = buscar_detalhes(app_id)
    dados_reviews = buscar_reviews(app_id)
    tags_steamspy = buscar_tags_steamspy(app_id)
    comparativo_preco = verificar_desconto_steam_na_epoca(
        app_id, item["inicio"], item["fim"]
    )

    if (
        isinstance(detalhes_json, dict)
        and chave_app in detalhes_json
        and isinstance(detalhes_json[chave_app], dict)
    ):
      app_data = detalhes_json[chave_app]

      if (
          app_data.get("success")
          and "data" in app_data
          and isinstance(app_data["data"], dict)
      ):
        if dados_reviews:
          resumo = dados_reviews.get("query_summary", {})
          app_data["data"]["reviews"] = {
              "query_summary": resumo,
              "total_matching": dados_reviews.get("total_matching"),
              "day_range_used": dados_reviews.get("day_range_used"),
          }
          print(
              "[Reviews] Resumo incorporado:"
              f" {resumo.get('total_reviews', 'N/D')} avaliações."
          )
        else:
          print(
              "[Reviews] Não foi possível obter as avaliações para o jogo"
              f" {app_id}."
          )

        app_data["data"]["steamspy_tags"] = tags_steamspy
        app_data["data"]["epic_free_period"] = periodo_epic
        app_data["data"]["steam_price_during_epic_free"] = comparativo_preco

        # Exibe no terminal o resultado da comparação de preço
        if comparativo_preco and comparativo_preco.get(
            "teve_registro_na_epoca"
        ):
          if comparativo_preco["estava_em_promocao_steam"]:
            print(
                "🏷️  [ITAD] Estava em promoção na Steam:"
                f" -{comparativo_preco['desconto_steam_pct']}% (R$"
                f" {comparativo_preco['preco_steam_epoca']})"
            )
          else:
            print(
                "💲 [ITAD] Preço cheio na Steam na época (R$"
                f" {comparativo_preco['preco_steam_epoca']})"
            )
        else:
          print("⚠️  [ITAD] Sem histórico de preço registrado nessa data.")

        caminho_saida = os.path.join(
            DIRETORIO_SAIDA, f"steam_gratis_{app_id}.json"
        )
        with open(caminho_saida, "w", encoding="utf-8") as f:
          json.dump(detalhes_json, f, ensure_ascii=False, indent=4)

        print(
            f"💾 Salvo com sucesso: steam_gratis_{app_id}.json"
            f" ({nome_encontrado})"
        )
      else:
        print(
            f"⚠️ Jogo {app_id} sem página pública ou indisponível na loja BR."
        )
    else:
      print(f"❌ Falha ao obter detalhes para o AppID {app_id}.")
  else:
    print("❌ Jogo não encontrado na Steam.")

  time.sleep(1)