# Pergunta 4.5 (agrupamento): É possível agrupar os jogos da Steam em perfis de mercado, e como esses perfis se distribuem entre Epic e GOG?

# Importa as ferramentas de agrupamento e redução de dimensão do scikit-learn
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler

# Marca os jogos que ficaram gratuitos na Epic (têm data de aquisição gratuita)
df["foi_gratis_epic"] = df["Data Aquisição Gratuita Epic"].notna()

# Seleciona todos os jogos da Steam que têm % positiva, preço e ano de lançamento
s = df[df["em_Steam"]].dropna(subset=["% Positivas Steam", "p_steam", "ano"]).copy()
# Mantém só jogos com pelo menos 10 reviews (com menos que isso a % positiva é instável)
s = s[s["Qtd Reviews Steam"] >= 10].copy()
# Popularidade: log10 do número de reviews (a variável é muito assimétrica)
s["log_reviews"] = np.log10(s["Qtd Reviews Steam"])
# Preço em log (somamos 1 para não dar erro nos jogos gratuitos, de preço 0)
s["log_preco"] = np.log10(s["p_steam"] + 1)
print("Jogos agrupados:", len(s))

# Variáveis do agrupamento: só dados da Steam. As lojas Epic e GOG entram depois, para descrever os grupos
cols_k = ["log_reviews", "% Positivas Steam", "log_preco", "ano"]
# Nomes curtos para tabelas e gráficos
rotulos = ["Reviews (log)", "% positivas", "Preço (log)", "Ano"]
# Padroniza as variáveis (média 0, desvio 1) para nenhuma dominar a distância por ter escala maior
Xk = StandardScaler().fit_transform(s[cols_k])

# Listas para guardar a inércia (cotovelo) e a silhueta de cada k
inercia, silhueta = [], []
ks = list(range(2, 9))
for k in ks:
    # Treina o K-Means com k grupos (n_init=10 repete com sementes diferentes e fica com o melhor)
    km = KMeans(n_clusters=k, n_init=10, random_state=42).fit(Xk)
    inercia.append(km.inertia_)
    # A silhueta é calculada numa amostra de 5.000 jogos para não ficar lenta com tantos jogos
    silhueta.append(silhouette_score(Xk, km.labels_, sample_size=5000, random_state=42))
# Mostra a silhueta de cada k
print(pd.Series(silhueta, index=ks).round(3).rename("silhueta"))

# Cria a figura com o cotovelo e a silhueta
fig, ax = plt.subplots(1, 2, figsize=(12, 4))
ax[0].plot(ks, inercia, marker="o")
ax[0].set_title("Método do cotovelo")
ax[0].set_xlabel("Número de grupos (k)")
ax[0].set_ylabel("Inércia")
ax[1].plot(ks, silhueta, marker="o", color="darkorange")
ax[1].set_title("Índice de silhueta")
ax[1].set_xlabel("Número de grupos (k)")
ax[1].set_ylabel("Silhueta")

plt.tight_layout()
plt.show()

# Número de grupos escolhido após olhar o cotovelo e a silhueta
K = 5
# Treina o K-Means final com K grupos
km = KMeans(n_clusters=K, n_init=10, random_state=42).fit(Xk)
# Guarda em cada jogo o grupo a que ele foi atribuído
s["perfil"] = km.labels_

# Descreve cada grupo pela mediana das variáveis originais (mais fácil de interpretar que as padronizadas)
perfil = s.groupby("perfil").agg(
    n_jogos=("Jogo", "size"),
    reviews=("Qtd Reviews Steam", "median"),
    pct_positivas=("% Positivas Steam", "median"),
    preco_steam=("p_steam", "median"),
    ano=("ano", "median"),
).round(1)
# Mostra a presença de cada grupo nas outras lojas: % dos jogos do grupo que estão na Epic, na GOG e que já foram gratuitos na Epic
lojas_tab = pd.DataFrame({
    "% na Epic": s.groupby("perfil")["em_Epic"].mean() * 100,
    "% na GOG": s.groupby("perfil")["em_GOG"].mean() * 100,
    "% já gratuito na Epic": s.groupby("perfil")["foi_gratis_epic"].mean() * 100,
}).round(1)
# Junta as duas tabelas e exibe
display(pd.concat([perfil, lojas_tab], axis=1))

# Valores gerais (todos os jogos agrupados), usados como linha de referência no gráfico de barras
base = pd.Series({"% na Epic": s["em_Epic"].mean() * 100, "% na GOG": s["em_GOG"].mean() * 100,
                  "% já gratuito na Epic": s["foi_gratis_epic"].mean() * 100})
print("Referência geral (%):")
print(base.round(1))

# Mapa de calor: média das variáveis padronizadas por grupo (positivo = acima da média geral)
padr = pd.DataFrame(Xk, columns=rotulos, index=s.index)
padr["perfil"] = s["perfil"]
heat = padr.groupby("perfil")[rotulos].mean()

# PCA: resume as 4 variáveis em 2 eixos só para desenhar os grupos num plano
pca = PCA(n_components=2, random_state=42)
pts = pca.fit_transform(Xk)
s["pc1"], s["pc2"] = pts[:, 0], pts[:, 1]
print("Variância explicada pelos 2 eixos do PCA:", round(pca.explained_variance_ratio_.sum() * 100, 1), "%")

# cria figuras para 1 e 2 gráficos respectivamente
fig, ax = plt.subplots(1, 1, figsize=(19, 5))
fig2, ax2 = plt.subplots(1, 2, figsize=(22, 8))

# Gráfico 1: dispersão no plano do PCA (amostra de 4.000 jogos para o gráfico não ficar pesado)
amostra = s.sample(4000, random_state=42)
sns.scatterplot(data=amostra, x="pc1", y="pc2", hue="perfil", palette="Set1", alpha=0.6, s=15, ax=ax)
ax.set_title("Perfis de jogos da Steam (PCA, amostra de 4.000)")
ax.set_xlabel("Eixo 1 do PCA")
ax.set_ylabel("Eixo 2 do PCA")
# Gráfico 2: mapa de calor com o perfil de cada grupo
sns.heatmap(heat, annot=True, fmt=".2f", cmap="RdBu_r", center=0, ax=ax2[0])
ax2[0].set_title("Perfil de cada grupo (variáveis padronizadas)", pad=20)
ax2[0].set_ylabel("Perfil")
# Gráfico 3: barras com a presença de cada perfil na Epic, na GOG e entre os já gratuitos na Epic
lojas_tab.plot(kind="bar", ax=ax2[1], rot=0, color=["#1b2838", "#8e44ad", "#09a811"])
ax2[1].set_title("Presença de cada perfil nas outras lojas", pad=20)
ax2[1].set_xlabel("Perfil")
ax2[1].set_ylabel("% dos jogos do perfil")
plt.tight_layout()
plt.show()

# Exemplos: os 4 jogos com mais reviews de cada perfil
for p in sorted(s["perfil"].unique()):
    top = s[s["perfil"] == p].nlargest(4, "Qtd Reviews Steam")["Jogo"].tolist()
    print(f"Perfil {p}:", ", ".join(top))