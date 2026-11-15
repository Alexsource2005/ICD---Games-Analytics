import json
import os
import re
import time
import math
import requests
from logger_utils import ativar_logger

ativar_logger("gog_log.txt")

DIRETORIO_SRC = os.path.dirname(os.path.abspath(__file__))
PASTA_RAIZ = os.path.dirname(DIRETORIO_SRC)
DIRETORIO_DADOS = os.path.join(PASTA_RAIZ, "dados", "raw")
ARQUIVO_SAVESTATE = os.path.join(DIRETORIO_DADOS, "gog_savestate.json")

os.makedirs(DIRETORIO_DADOS, exist_ok=True)

headers = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}

MAPA_TAGS = {
    "Action": "Ação",
    "Adventure": "Aventura",
    "Atmospheric": "Atmosférico",
    "Cozy": "Aconchegante",
    "Difficult": "Difícil",
    "Open World": "Mundo Aberto",
    "Physics": "Física",
    "Racing": "Corrida",
    "Rally": "Corrida",
    "Relaxing": "Relaxante",
    "Shooter": "Tiro",
    "Simulation": "Simulação",
    "Story Rich": "Rico em História",
    "Strategy": "Estratégia",
    "Survival": "Sobrevivência",
}


def limpar_nome(nome):
    nome_limpo = re.sub(r"[™®©]", "", nome)
    nome_limpo = re.sub(r"[^\w\s\-\']", "", nome_limpo)
    return nome_limpo.strip()


def gerar_chave_normalizada(nome):
    """Gera uma chave normalizada para comparar nomes de jogos com segurança."""
    if not nome:
        return ""
    limpo = re.sub(r"[™®©]", "", str(nome)).lower()
    limpo = re.sub(r"[\W_]+", " ", limpo)
    return " ".join(limpo.split())


def salvar_json_atomico(caminho, dados):
    """Salva um arquivo JSON de forma atômica para evitar corrupção em interrupções."""
    caminho_tmp = f"{caminho}.tmp"
    with open(caminho_tmp, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=4)
    os.replace(caminho_tmp, caminho)


def carregar_e_sincronizar_savestate():
    """
    Carrega o savestate existente e o sincroniza com os arquivos gog_*.json
    presentes em DIRETORIO_DADOS.
    """
    savestate = {
        "encontrados": {},
        "nao_encontrados": []
    }

    if os.path.exists(ARQUIVO_SAVESTATE):
        try:
            with open(ARQUIVO_SAVESTATE, "r", encoding="utf-8") as f:
                dados_salvos = json.load(f)
            if isinstance(dados_salvos, dict):
                savestate["encontrados"] = dados_salvos.get("encontrados", {})
                savestate["nao_encontrados"] = dados_salvos.get("nao_encontrados", [])
        except Exception as e:
            print(f"⚠️ Não foi possível ler '{ARQUIVO_SAVESTATE}', recriando a partir dos JSONs locais: {e}")

    arquivos_gog_existentes = {
        arq for arq in os.listdir(DIRETORIO_DADOS)
        if arq.startswith("gog_") and arq.endswith(".json") and arq != os.path.basename(ARQUIVO_SAVESTATE)
    }

    # Remove do savestate entradas cujo arquivo gog_*.json foi apagado do disco
    savestate["encontrados"] = {
        nome_jogo: nome_arq
        for nome_jogo, nome_arq in savestate["encontrados"].items()
        if nome_arq in arquivos_gog_existentes
    }

    chaves_ja_analisadas = set()

    # Indexa todos os arquivos gog_*.json já presentes no diretório
    for arq in arquivos_gog_existentes:
        caminho_arq = os.path.join(DIRETORIO_DADOS, arq)
        try:
            with open(caminho_arq, "r", encoding="utf-8") as f:
                conteudo = json.load(f)

            titulo = conteudo.get("title")
            termo_origem = conteudo.get("termo_busca_origem")

            if titulo:
                chaves_ja_analisadas.add(gerar_chave_normalizada(titulo))
            if termo_origem:
                chaves_ja_analisadas.add(gerar_chave_normalizada(termo_origem))
                savestate["encontrados"].setdefault(termo_origem, arq)
            elif titulo:
                savestate["encontrados"].setdefault(titulo, arq)

        except Exception as e:
            print(f"⚠️ Erro ao ler arquivo existente '{arq}': {e}")

    # Garante que todas as entradas válidas do savestate estejam no conjunto de pulo
    for nome_jogo in savestate["encontrados"]:
        chaves_ja_analisadas.add(gerar_chave_normalizada(nome_jogo))

    # Filtra nao_encontrados caso algum jogo tenha sido coletado posteriormente
    nao_encontrados_filtrados = []
    for nome_jogo in savestate["nao_encontrados"]:
        chave = gerar_chave_normalizada(nome_jogo)
        if chave not in chaves_ja_analisadas:
            chaves_ja_analisadas.add(chave)
            nao_encontrados_filtrados.append(nome_jogo)

    savestate["nao_encontrados"] = nao_encontrados_filtrados
    chaves_ja_analisadas.discard("")

    salvar_json_atomico(ARQUIVO_SAVESTATE, savestate)

    print(
        f"💾 Savestate sincronizado: {len(arquivos_gog_existentes)} arquivos GOG locais, "
        f"{len(savestate['nao_encontrados'])} marcados como não encontrados."
    )

    return savestate, chaves_ja_analisadas


def traduzir_estrutura(lista_itens):
    """Traduz o campo 'name' em listas de tags ou gêneros retornadas pela GOG."""
    if not isinstance(lista_itens, list):
        return lista_itens

    itens_traduzidos = []
    for item in lista_itens:
        if isinstance(item, dict):
            nome_en = item.get("name", "")
            item_copia = item.copy()
            # Substitui 'name' pelo termo em PT-BR (ou mantém o original se não estiver no dicionário)
            item_copia["name"] = MAPA_TAGS.get(nome_en, nome_en)
            item_copia["name_en"] = nome_en  # Opcional: preserva o nome original em inglês
            itens_traduzidos.append(item_copia)
        else:
            itens_traduzidos.append(item)

    return itens_traduzidos


def buscar_jogo_gog(nome_original):
    nome_busca = limpar_nome(nome_original)

    url = "https://catalog.gog.com/v1/catalog"

    params = {
        "limit": 5,
        "productType": "in:game",
        "query": f"like:{nome_busca}",
        "locale": "en-US",
        "countryCode": "BR",
        "currencyCode": "BRL",
        "expand": "genres, tags",
    }

    try:
        response = requests.get(
            url,
            params=params,
            headers=headers,
            timeout=10
        )

        if response.status_code == 200:
            dados = response.json()
            products = dados.get("products", [])

            if products:
                palavras_orig = set(nome_busca.lower().split())
                nums_orig = re.findall(r"\d+", nome_busca)

                for prod in products:
                    titulo_prod = prod.get("title", "").lower()
                    palavras_prod = set(titulo_prod.split())
                    nums_prod = re.findall(r"\d+", titulo_prod)

                    if nums_orig != nums_prod:
                        continue

                    intersecao = palavras_orig.intersection(palavras_prod)

                    if len(intersecao) >= max(1, len(palavras_orig) - 1):
                        return prod

    except Exception as e:
        print(
            f"⚠️ Erro na consulta à GOG "
            f"para '{nome_original}': {e}"
        )

    return None


def converter_inteiro(valor):
    """Converte valores de contagem retornados pela API para int."""
    try:
        if valor is None:
            return None

        return int(float(valor))

    except (TypeError, ValueError):
        return None


def normalizar_nota_review(valor):
    """
    Normaliza a nota de uma avaliação individual para escala de 0 a 5.

    A API antiga da GOG representa estrelas multiplicadas por 10
    (30 = 3 estrelas).
    """
    try:
        nota = float(valor)

    except (TypeError, ValueError):
        return None

    if 0 <= nota <= 5:
        return nota

    if 0 < nota <= 50:
        return nota / 10

    return None


def normalizar_nota_media(valor):
    """Normaliza a média do endpoint reviews.gog.com para escala de 0 a 5."""
    try:
        nota = float(valor)

    except (TypeError, ValueError):
        return None

    if 0 <= nota <= 5:
        return round(nota, 2)

    # Algumas respostas GOG representam a média em décimos de estrela.
    if 0 < nota <= 50:
        return round(nota / 10, 2)

    # Fallback: API de detalhes da GOG usa rating em escala de 0 a 500.
    if 0 < nota <= 500:
        return round(nota / 100, 2)

    return None


def localizar_lista_reviews(payload):
    """
    Localiza a lista de avaliações em estruturas aninhadas como _embedded.

    Retorna a primeira lista cujos itens tenham algum campo de nota.
    """
    chaves_nota = {
        "rating",
        "overallRating",
        "stars",
        "score"
    }

    fila = [payload]
    listas_vazias = []

    while fila:
        atual = fila.pop(0)

        if isinstance(atual, dict):
            for valor in atual.values():

                if isinstance(valor, list):
                    if valor and any(
                        isinstance(item, dict)
                        and any(chave in item for chave in chaves_nota)
                        for item in valor
                    ):
                        return valor

                    if not valor:
                        listas_vazias.append(valor)

                    else:
                        fila.append(valor)

                elif isinstance(valor, dict):
                    fila.append(valor)

        elif isinstance(atual, list):
            fila.extend(atual)

    return listas_vazias[0] if listas_vazias else []


def extrair_nota_individual(review):
    """Extrai e normaliza a nota de uma avaliação individual."""

    if not isinstance(review, dict):
        return None

    # Estrutura utilizada pela API atual da GOG:
    # rating = {"value": 30, ...}
    rating = review.get("rating")

    if isinstance(rating, dict):
        for campo in ("value", "rating", "stars", "score"):
            if rating.get(campo) is not None:
                return normalizar_nota_review(rating[campo])

    # Compatibilidade com estruturas alternativas
    elif rating is not None:
        return normalizar_nota_review(rating)

    for campo in ("overallRating", "stars", "score", "value"):
        if review.get(campo) is not None:
            return normalizar_nota_review(review[campo])

    return None


def obter_chave_review(review):
    """Gera uma chave para evitar contar duas vezes avaliações repetidas."""
    if not isinstance(review, dict):
        return None

    for campo in ("id", "reviewId", "_id"):
        if review.get(campo) is not None:
            return str(review[campo])

    return json.dumps(
        review,
        sort_keys=True,
        ensure_ascii=False
    )


def fazer_requisicao_com_retry(url, params=None, headers=None, timeout=20, max_tentativas=3):
    """Realiza uma requisição HTTP com re-tentativas automáticas em caso de erro de conexão ou timeout"""
    for tentativa in range(1, max_tentativas + 1):
        try:
            resposta = requests.get(url, params=params, headers=headers, timeout=timeout)
            resposta.raise_for_status()
            return resposta
        except requests.RequestException as e:
            if tentativa < max_tentativas:
                tempo_espera = tentativa * 3
                print(f"⚠️ Instabilidade (tentativa {tentativa}/{max_tentativas}) na URL... Aguardando {tempo_espera}s: {e}")
                time.sleep(tempo_espera)
            else:
                raise e


def coletar_reviews_gog(prod_id, produto_gog=None, detalhes_json=None):
    """
    Consulta o endpoint público de reviews da GOG.

    Registra quantidade e média mesmo quando a lista individual não pode
    ser totalmente recuperada.

    Só calcula a porcentagem positiva quando todas as avaliações
    contabilizadas foram coletadas e possuem nota.

    Considera positiva nota >= 4 estrelas.
    """

    url = f"https://reviews.gog.com/v1/products/{prod_id}/reviews"

    limite = 60
    max_paginas = 1000

    params_base = {
        "order": "desc:votes",
        "limit": limite
        # Não aplicamos filtro de idioma para não restringir a população.
    }

    resumo_api = {}
    reviews_por_id = {}
    paginas_total = None
    total_reviews = None
    media = None
    coleta_completa = False
    erro_consulta = None

    try:
        resposta = fazer_requisicao_com_retry(url, params={**params_base, "page": 1}, headers=headers, timeout=20)

        primeira_pagina = resposta.json()

        if not isinstance(primeira_pagina, dict):
            raise ValueError(
                "Resposta inesperada da API de avaliações."
            )

        resumo_api = primeira_pagina

        total_reviews = converter_inteiro(
            primeira_pagina.get("reviewCount")
        )

        paginas_total = converter_inteiro(
            primeira_pagina.get("pages")
        )

        media = normalizar_nota_media(
            primeira_pagina.get("overallAvgRating")
        )

        if media is None:
            media = normalizar_nota_media(
                primeira_pagina.get("filteredAvgRating")
            )

        paginas_a_consultar = paginas_total

        if paginas_a_consultar is None and total_reviews is not None:
            paginas_a_consultar = math.ceil(
                total_reviews / limite
            )

        if paginas_a_consultar is None:
            # Sem total e sem número de páginas, não presumimos que
            # a primeira página represente o conjunto completo.
            paginas_a_consultar = 1

        if paginas_a_consultar > max_paginas:
            print(
                f"   ⚠️ GOG informou {paginas_a_consultar} páginas; "
                f"limite de segurança: {max_paginas}."
            )

        paginas_limite = min(
            paginas_a_consultar,
            max_paginas
        )

        paginas_ok = True
        ultima_pagina_tinha_menos_que_limite = False

        for pagina in range(1, paginas_limite + 1):

            if pagina == 1:
                dados_pagina = primeira_pagina

            else:
                try:
                    resp_pagina = fazer_requisicao_com_retry(url, params={**params_base, "page": pagina}, headers=headers, timeout=20)
                    dados_pagina = resp_pagina.json()

                except (requests.RequestException, ValueError) as erro:
                    print(
                        f"   ⚠️ Falha na página {pagina} "
                        f"de reviews da GOG: {erro}"
                    )

                    paginas_ok = False
                    break

                time.sleep(0.15)

            reviews = localizar_lista_reviews(dados_pagina)

            if not reviews:
                ultima_pagina_tinha_menos_que_limite = True

                if total_reviews == 0:
                    break

                # Se a API declarou mais páginas, uma página vazia
                # antes do final significa que a coleta não foi completa.
                if pagina < paginas_limite:
                    paginas_ok = False

                break

            ultima_pagina_tinha_menos_que_limite = (
                len(reviews) < limite
            )

            novos_na_pagina = 0

            for review in reviews:
                chave = obter_chave_review(review)

                if chave is None or chave in reviews_por_id:
                    continue

                reviews_por_id[chave] = review
                novos_na_pagina += 1

            # Uma página repetida pode indicar que o parâmetro de
            # paginação não foi reconhecido pelo endpoint.
            if pagina > 1 and novos_na_pagina == 0:
                paginas_ok = False
                break

        if paginas_total is not None:
            todas_paginas_consultadas = (
                paginas_ok and paginas_total <= max_paginas
            )

        elif total_reviews is not None:
            todas_paginas_consultadas = (
                paginas_ok
                and len(reviews_por_id) >= total_reviews
            )

        else:
            # Sem metadados de paginação, só consideramos completa
            # quando a última página tem menos itens que o limite.
            todas_paginas_consultadas = (
                paginas_ok
                and ultima_pagina_tinha_menos_que_limite
            )

        reviews_coletadas = list(reviews_por_id.values())

        notas = [
            nota
            for nota in (
                extrair_nota_individual(review)
                for review in reviews_coletadas
            )
            if nota is not None
        ]

        # Se a API não informar a contagem agregada, usa a quantidade
        # efetivamente recuperada, desde que a paginação tenha terminado.
        if total_reviews is None and todas_paginas_consultadas:
            total_reviews = len(reviews_coletadas)

        coleta_completa = (
            todas_paginas_consultadas
            and total_reviews is not None
            and len(reviews_coletadas) == total_reviews
            and len(notas) == len(reviews_coletadas)
        )

        positivas = (
            sum(1 for nota in notas if nota >= 4)
            if coleta_completa
            else None
        )

        percentual_positivo = (
            round((positivas / total_reviews) * 100, 2)
            if (
                coleta_completa
                and total_reviews
                and positivas is not None
            )
            else None
        )

    except (
        requests.RequestException,
        ValueError,
        TypeError
    ) as erro:

        erro_consulta = str(erro)

        reviews_coletadas = []
        notas = []
        positivas = None
        percentual_positivo = None
        coleta_completa = False

    # Se o endpoint de reviews não forneceu média, tenta a propriedade
    # rating do endpoint de detalhes da GOG (escala de 0 a 500).
    if media is None:

        candidatos_media = []

        if isinstance(detalhes_json, dict):
            candidatos_media.append(
                detalhes_json.get("rating")
            )

        if isinstance(produto_gog, dict):
            candidatos_media.append(
                produto_gog.get("rating")
            )

        for candidato in candidatos_media:
            media = normalizar_nota_media(candidato)

            if media is not None:
                break

    # Só usa zero como quantidade quando a API explicitamente informou zero.
    status = "ok"

    if total_reviews == 0:
        status = "sem_avaliacoes"

    elif coleta_completa:
        status = "calculado_com_todas_as_reviews"

    elif media is not None or total_reviews is not None:
        status = "dados_agregados_disponiveis_percentual_indisponivel"

    else:
        status = "nota_media_indisponivel"

    resultado = {
        "review_count": total_reviews,
        "positive_review_count": positivas,
        "positive_percentage": percentual_positivo,
        "average_rating": media,
        "positive_threshold_stars": 3,
        "reviews_collected": len(reviews_por_id),
        "reviews_with_rating": len(notas),
        "all_reviews_collected": coleta_completa,
        "source": "GOG reviews API",
        "status": status
    }

    if erro_consulta:
        resultado["error"] = erro_consulta

    print(
        "   ↳ Reviews GOG: "
        f"total={resultado['review_count']}, "
        f"positivas={resultado['positive_review_count']}, "
        f"percentual={resultado['positive_percentage']}, "
        f"média={resultado['average_rating']}, "
        f"status={resultado['status']}"
    )

    return resultado


def coletar_gog_por_json():
    nomes_jogos = set()

    arquivos_origem = [
        arq for arq in os.listdir(DIRETORIO_DADOS)
        if arq.endswith(".json") and (arq.startswith("steam_") or arq.startswith("epic_"))
    ]

    print(f"📂 Lendo {len(arquivos_origem)} arquivos locais (Steam e Epic) em '{DIRETORIO_DADOS}'...")

    for i, arquivo in enumerate(arquivos_origem, start=1):
        caminho = os.path.join(DIRETORIO_DADOS, arquivo)

        try:
            with open(caminho, "r", encoding="utf-8") as f:
                data = json.load(f)

            nome_jogo = None

            if arquivo.startswith("steam_"):
                for key, val in data.items():
                    if isinstance(val, dict) and "data" in val:
                        nome_jogo = val["data"].get("name")
                        break

            elif arquivo.startswith("epic_"):
                nome_jogo = data.get("title") or data.get("appName")

            if nome_jogo:
                nome_limpo = re.sub(r"[™®©]", "", nome_jogo).strip()

                if nome_limpo:
                    nomes_jogos.add(nome_limpo)

        except Exception as e:
            print(f"⚠️ Ignorando '{arquivo}' por erro de leitura: {e}")
            continue

        if i % 2000 == 0:
            print(f"   ↳ {i}/{len(arquivos_origem)} arquivos verificados...")

    print(
        f"✅ Total de jogos únicos extraídos para busca "
        f"na GOG: {len(nomes_jogos)}"
    )

    savestate, chaves_ja_analisadas = carregar_e_sincronizar_savestate()

    jogos_ordenados = sorted(nomes_jogos)
    total_jogos = len(jogos_ordenados)
    pendentes = sum(
        1 for nome in jogos_ordenados
        if gerar_chave_normalizada(nome) not in chaves_ja_analisadas
    )

    print(
        f"📊 Resumo da fila: {total_jogos - pendentes} já analisados (serão pulados) | "
        f"{pendentes} pendentes."
    )

    # ---------------------------------------------------------
    # COLETA DOS JOGOS NA GOG
    # ---------------------------------------------------------

    try:
        for indice, nome in enumerate(jogos_ordenados, start=1):
            chave_nome = gerar_chave_normalizada(nome)

            if chave_nome in chaves_ja_analisadas:
                print(
                    f"[{indice}/{total_jogos}] "
                    f"⏭️ Pulando (já analisado): {nome}"
                )
                continue

            print(
                f"\n[{indice}/{total_jogos}] "
                f"Pesquisando na GOG: {nome}"
            )

            produto_gog = buscar_jogo_gog(nome)

            if produto_gog:
                prod_id = produto_gog.get("id")
                titulo_gog = produto_gog.get("title")
                nome_arquivo_saida = f"gog_{prod_id}.json"
                caminho_saida = os.path.join(DIRETORIO_DADOS, nome_arquivo_saida)

                # Caso o gog_<id>.json já exista no disco (ex: título na GOG difere do nome na Steam/Epic)
                if os.path.exists(caminho_saida):
                    print(
                        f"   ⏭️ Arquivo '{nome_arquivo_saida}' já existe no disco ({titulo_gog}). "
                        f"Registrando no savestate e pulando..."
                    )
                    savestate["encontrados"][nome] = nome_arquivo_saida
                    chaves_ja_analisadas.add(chave_nome)
                    if titulo_gog:
                        chaves_ja_analisadas.add(gerar_chave_normalizada(titulo_gog))
                    salvar_json_atomico(ARQUIVO_SAVESTATE, savestate)
                    time.sleep(0.5)
                    continue

                detalhes_url = (
                    f"https://api.gog.com/products/{prod_id}?locale=en_US"
                )

                try:
                    resp_detalhes = requests.get(
                        detalhes_url,
                        headers=headers,
                        timeout=10
                    )

                    if resp_detalhes.status_code == 200:
                        detalhes_json = resp_detalhes.json()
                        detalhes_json["price"] = produto_gog.get("price")
                    else:
                        detalhes_json = produto_gog

                except Exception:
                    detalhes_json = produto_gog

                detalhes_json["genres"] = (
                    detalhes_json.get("genres")
                    or produto_gog.get("genres", [])
                )

                detalhes_json["tags"] = (
                    detalhes_json.get("tags")
                    or produto_gog.get("tags", [])
                )

                # Consulta total de avaliações, percentual positivo e nota média.
                detalhes_json["gog_reviews"] = coletar_reviews_gog(
                    prod_id=prod_id,
                    produto_gog=produto_gog,
                    detalhes_json=detalhes_json
                )

                detalhes_json["genres"] = traduzir_estrutura(detalhes_json.get("genres", []))
                detalhes_json["tags"] = traduzir_estrutura(detalhes_json.get("tags", []))
                detalhes_json["termo_busca_origem"] = nome

                salvar_json_atomico(caminho_saida, detalhes_json)

                savestate["encontrados"][nome] = nome_arquivo_saida
                chaves_ja_analisadas.add(chave_nome)
                if titulo_gog:
                    chaves_ja_analisadas.add(gerar_chave_normalizada(titulo_gog))
                salvar_json_atomico(ARQUIVO_SAVESTATE, savestate)

                print(
                    f"   💾 Salvo com sucesso: "
                    f"{nome_arquivo_saida} ({titulo_gog})"
                )

            else:
                print("   ❌ Jogo não encontrado na GOG.")
                savestate["nao_encontrados"].append(nome)
                chaves_ja_analisadas.add(chave_nome)
                salvar_json_atomico(ARQUIVO_SAVESTATE, savestate)

            time.sleep(0.5)

    except KeyboardInterrupt:
        salvar_json_atomico(ARQUIVO_SAVESTATE, savestate)
        print(
            "\n🛑 Execução interrompida pelo usuário. "
            f"Savestate salvo com segurança em '{ARQUIVO_SAVESTATE}'."
        )


if __name__ == "__main__":
    coletar_gog_por_json()