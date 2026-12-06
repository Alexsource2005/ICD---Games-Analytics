import re
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from scipy import stats

df = pd.read_csv("dados/processed/tabela_comparativa_jogos.csv", encoding="utf-8-sig")
df.columns = df.columns.str.strip()

# Define uma função que converte um texto de preço em número
def preco(s):
    if pd.isna(s): return np.nan
    s = str(s)
    if "Grátis" in s: return 0.0
    s = s.split("(")[0].replace("R$", "").replace(".", "").replace(",", ".").strip()
    try: return float(s)
    except ValueError: return np.nan # "Indisponível na época"

# Define uma função que extrai o percentual de desconto de um texto de preço
def desconto(s):
    m = re.search(r"\(-(\d+)%\)", str(s))
    return int(m.group(1)) if m else 0

# Define uma função que converte a faixa de donos "10,470 - 17,450" no ponto médio da faixa
def donos(s):
    if "-" not in str(s): return np.nan # "Desconhecido"
    lo, hi = [int(x.replace(",", "")) for x in s.split(" - ")]
    # Devolve a média entre o limite inferior e o superior
    return (lo + hi) / 2

# Cria colunas numéricas de preço para cada loja, aplicando a função preco() em cada linha
for c in ["Preço Steam", "Preço Epic", "Preço GOG"]:
    df[c + " (num)"] = df[c].apply(preco)

# Cria a coluna com o preço da Steam durante a gratuidade da Epic, já como número
df["preco_steam_gratis"] = df["Preço Steam Durante Data de Aquisição Gratuita Epic"].apply(preco)
# Cria a coluna com o percentual de desconto da Steam nessa mesma época
df["desconto_steam"] = df["Preço Steam Durante Data de Aquisição Gratuita Epic"].apply(desconto)

# Pega a coluna de variação de vendas
df["var_vendas"] = pd.to_numeric(
    df["Variação Vendas Steam Durante Data de Aquisição Gratuita Epic"].str.replace("%", "").str.replace("+", ""), errors="coerce"
) # "Indisponivel" -> NaN

# Converte a faixa de donos para o ponto médio numérico
df["donos_medio"] = df["Estimativa Donos Steam"].apply(donos)
# Cria o log10 dos donos, que deixa a distribuição menos assimétrica
df["log_donos"] = np.log10(df["donos_medio"])

df["p_steam"] = df["Preço Steam (num)"]
df["p_epic"] = df["Preço Epic (num)"]
df["p_gog"] = df["Preço GOG (num)"]

# Converte a data de lançamento (texto dd/mm/aaaa) para data de verdade; erros viram NaT (data ausente)
df["lancamento"] = pd.to_datetime(df["Data de lançamento"], dayfirst=True, errors="coerce")
df["ano"] = df["lancamento"].dt.year

# Transforma as colunas "Disponível na ..." (Sim/Não) em True/False
for loja in ["Steam", "Epic", "GOG"]:
    df["em_" + loja] = df["Disponível na " + loja] == "Sim"

# Conta em quantas lojas (1, 2 ou 3) cada jogo está disponível
df["n_lojas"] = df[["em_Steam", "em_Epic", "em_GOG"]].sum(axis=1)
