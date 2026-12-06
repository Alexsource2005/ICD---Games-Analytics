# "A popularidade de um jogo se relaciona com sua aprovação geral?"

# Importa as ferramentas de regressão e padronização do scikit-learn
from sklearn.linear_model import LinearRegression
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import train_test_split

# Mantém só jogos com % positiva, preço da Steam e ano de lançamento
r = df.dropna(subset=["% Positivas Steam", "p_steam", "ano"]).copy()
# Mantém só jogos com pelo menos 50 reviews na Steam
r = r[r["Qtd Reviews Steam"] >= 50]
r["log_reviews"] = np.log10(r["Qtd Reviews Steam"])
# Log do preço (somar 1 para não dar erro nos jogos gratuitos)
r["log_preco"] = np.log10(r["p_steam"] + 1)
# Transforma a presença na Epic e na GOG em 0/1 para entrar na regressão
r["em_Epic"] = r["em_Epic"].astype(int)
r["em_GOG"] = r["em_GOG"].astype(int)
print("Jogos usados:", len(r))

# Correlação de Spearman simples entre popularidade e aprovação
rho, p_rho = stats.spearmanr(r["log_reviews"], r["% Positivas Steam"])
print(f"Spearman (log reviews x % positivas): rho = {rho:.2f}, p-valor = {p_rho}")

# Define as variáveis explicativas (X) e a variável que queremos explicar (y)
features = ["log_reviews", "log_preco", "ano", "em_Epic", "em_GOG"]
X = r[features]
y = r["% Positivas Steam"]
# Separa 75% dos jogos para treino e 25% para teste (random_state deixa o resultado reproduzível)
X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.25, random_state=42)
# Padroniza as variáveis usando só o treino; assim os coeficientes são comparáveis
scaler = StandardScaler()
X_tr_s = scaler.fit_transform(X_tr)
X_te_s = scaler.transform(X_te)
# Cria e treina o modelo de regressão linear
modelo = LinearRegression().fit(X_tr_s, y_tr)
# Mostra o R² no treino e no teste (proporção da variação de aprovação explicada pelo modelo)
print(f"R² treino: {modelo.score(X_tr_s, y_tr):.3f} | R² teste: {modelo.score(X_te_s, y_te):.3f}")
# Monta os coeficientes: quantos pontos de % positiva mudam por 1 desvio padrão da variável
coef = pd.Series(modelo.coef_, index=features).sort_values()
print(coef.round(2))

# Cria a figura com 1 gráfico
fig, ax = plt.subplots(1, 1, figsize=(17, 8))

# Gráfico 1: mapa de densidade (hexbin) de popularidade x aprovação, por haver muitos pontos
hb = ax.hexbin(r["log_reviews"], r["% Positivas Steam"], gridsize=35, cmap="viridis", mincnt=1)
# Barra de cores indicando quantos jogos há em cada hexágono
plt.colorbar(hb, ax=ax, label="Nº de jogos")
# Ajusta uma reta simples (grau 1) aos dados e desenha por cima
a, b = np.polyfit(r["log_reviews"], r["% Positivas Steam"], 1)
xs = np.linspace(r["log_reviews"].min(), r["log_reviews"].max(), 50)
ax.plot(xs, a*xs + b, "r--", label="Reta de regressão")
ax.set_title("Popularidade x aprovação (Steam)", pad=20)
ax.set_xlabel("log10(nº de reviews)")
ax.set_ylabel("% de avaliações positivas")
ax.legend()

# Cria uma figura com 2 gráficos
fig2, ax2 = plt.subplots(1, 2, figsize=(17, 7))
# Gráfico 2: mediana da aprovação conforme o número de lojas em que o jogo está disponível
r.groupby("n_lojas")["% Positivas Steam"].median().plot(kind="bar", ax=ax2[0], color="#2980b9", rot=0)
ax2[0].set_title("Aprovação mediana por nº de lojas", pad=20)
ax2[0].set_xlabel("Nº de lojas em que o jogo está disponível")
ax2[0].set_ylabel("Mediana de % positivas na Steam")
ax2[0].set_ylim(0, 100)

# Gráfico 3: coeficientes padronizados da regressão
coef.plot(kind="barh", ax=ax2[1], color="#27ae60")
# Linha vertical em 0 (efeito nulo)
ax2[1].axvline(0, color="black", lw=1)
ax2[1].set_title("Coeficientes da regressão (variáveis padronizadas)")
ax2[1].set_xlabel("Mudança em pontos de % positiva por 1 desvio padrão")

plt.tight_layout()
plt.show()