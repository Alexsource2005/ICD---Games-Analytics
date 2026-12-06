import re
import numpy as np
import pandas as pd
import os
import matplotlib.pyplot as plt
import seaborn as sns
from scipy import stats

DIRETORIO_ANA = os.path.dirname(os.path.abspath(__file__))
PASTA_RAIZ = os.path.dirname(DIRETORIO_ANA)
DIRETORIO_PROCESSED = os.path.join(PASTA_RAIZ, "dados", "processed")
DIRETORIO_GRAFICOS = os.path.join(PASTA_RAIZ, "analises", "graficos")

df = pd.read_csv(os.path.join(DIRETORIO_PROCESSED, "tabela_comparativa_jogos.csv"), encoding="utf-8-sig")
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

#cria a coluna com o preço da Steam durante a gratuicidade da Epic, já como número
df["preco_steam_gratis"] = df["Preço Steam Durante Data de Aquisição Gratuita Epic"].apply(preco)
# Cria a coluna com o percentual de desconto da Steam nessa mesma época
df["desconto_steam"] = df["Preço Steam Durante Data de Aquisição Gratuita Epic"].apply(desconto)

# Pega a coluna de variação de vendas
df["var_vendas"] = pd.to_numeric(
    df["Variação Vendas Steam Durante Data de Aquisição Gratuita Epic"].str.replace("%", "").str.replace("+", ""), errors="coerce"
) # "Indisponivel" -> NaN

# Converte a faixa de donos para o ponto médio numérico
df["donos_medio"] = df["Estimativa Donos Steam"].apply(donos)
# Crua o log10 dos donos, que deixa a distribuição menos assimétrica
df["log_donos"] = np.log10(df["donos_medio"])

#Converte a data de lançamento (texto dd/mm/aaaa) para data de verdade; erros viram NaT (data ausente)
df["lancamento"] = pd.to_datetime(df["Data de lançamento"], dayfirst=True, errors="coerce")
df["ano"] = df["lancamento"].dt.year

# Separa o período gratuito em duas colunas: início e fim
datas = df["Data Aquisição Gratuita Epic"].str.split(" - ", expand=True)
# Cibverte o início do período gratuito para data
df["gratis_inicio"] = pd.to_datetime(datas[0], dayfirst=True, errors="coerce")
# Cria uma coluna True/False indicando se o jogo ficou gratuito na Epic
df["foi_gratis_epic"] = df["gratis_inicio"].notna()


from sklearn.preprocessing import StandardScaler
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA

features = [
    "Preço Steam (num)", "Preço Epic (num)", "Preço GOG (num)",
    "% Positivas Steam", "Nota Média Epic", "Nota Média GOG", "log_donos"
]

q6 = df[features].dropna().copy()
print(f"Jogos completos nas 3 lojas para agrupamento: {len(q6)}")

# 1. Padronização das variáveis (média 0, desvio padrão 1)
scaler = StandardScaler()
X_scaled = scaler.fit_transform(q6)

# 2. Agrupamento com K-Means (k=3 perfis)
kmeans = KMeans(n_clusters=3, random_state=42, n_init=10)
q6["Cluster"] = kmeans.fit_predict(X_scaled)

# Resumo das medianas por cluster
print(q6.groupby("Cluster").median().round(2))

# 3. Redução de dimensionalidade (PCA) apenas para visualizar os clusters em 2D
pca = PCA(n_components=2)
coords = pca.fit_transform(X_scaled)
q6["PCA1"], q6["PCA2"] = coords[:, 0], coords[:, 1]

fig, ax = plt.subplots(1, 2, figsize=(13, 5))

# Gráfico 1: Dispersão dos Clusters via PCA
sns.scatterplot(data=q6, x="PCA1", y="PCA2", hue="Cluster", palette="viridis", s=50, alpha=0.8, ax=ax[0])
ax[0].set_title("Agrupamento K-Means dos Jogos nas 3 Lojas (Projeção PCA)")
ax[0].set_xlabel(f"PC1 ({pca.explained_variance_ratio_[0]*100:.1f}% variância)")
ax[0].set_ylabel(f"PC2 ({pca.explained_variance_ratio_[1]*100:.1f}% variância)")

# Gráfico 2: Heatmap dos perfis médios padronizados
centros = pd.DataFrame(kmeans.cluster_centers_, columns=["P. Steam", "P. Epic", "P. GOG", "% Steam", "Nota Epic", "Nota GOG", "Log Donos"])
sns.heatmap(centros, annot=True, cmap="coolwarm", center=0, ax=ax[1])
ax[1].set_title("Perfil dos Clusters (Z-Score dos Centróides)")
ax[1].set_ylabel("Cluster")

plt.tight_layout()
plt.show()