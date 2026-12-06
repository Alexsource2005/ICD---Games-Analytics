# "É possível agrupar os jogos disponíveis nas três lojas em perfis distintos de mercado?"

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