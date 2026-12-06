# "Existe diferença significativa nos preços praticados entre Steam, Epic Games e GOG para os mesmos jogos?"

# Lista as colunas de preço e define como cada loja aparece nos gráficos
lojas = ["p_steam", "p_epic", "p_gog"]
nomes = {"p_steam": "Steam", "p_epic": "Epic", "p_gog": "GOG"}

# Mantém só os jogos que têm preço nas 3 lojas 
tres = df[["Jogo"] + lojas].dropna()
# Remove jogos gratuitos (preço 0)
tres = tres[(tres[lojas] > 0).all(axis=1)].copy()

print("Jogos com preço pago nas 3 lojas:", len(tres))
print(tres[lojas].describe().round(2))

# Teste de Friedman: compara 3 grupos pareados (mesmo jogo nas 3 lojas)
est, p_fried = stats.friedmanchisquare(tres["p_steam"], tres["p_epic"], tres["p_gog"])
print(f"friedman: p-valor = {p_fried:.3g}")

resultados = []
for a, b in [("p_steam", "p_epic"), ("p_steam", "p_gog"), ("p_epic", "p_gog")]:
    dif = tres[a] - tres[b]
    # aplica o teste de wilcoxon pareado
    _, p_par = stats.wilcoxon(tres[a], tres[b])
    resultados.append({
        "Comparação": f"{nomes[a]} - {nomes[b]}",
        "Mediana da diferença (R$)": dif.median(),
        "% de jogos com preço igual": (dif==0).mean() * 100,
        "p-valor (Bonferroni)": min(p_par * 3, 1),
    })
display(pd.DataFrame(resultados).round({"Mediana da diferença (R$)": 2, "% de jogos com preço igual": 1}))

menor = tres[lojas].min(axis=1)
# Calcula, para cada loja, a porcentagem de jogos em que ela tem o menor preço (empates contam para todas)
pct_barata = pd.Series({nomes[c]: (tres[c] == menor).mean() * 100 for c in lojas})
print("% de jogos em que a loja está entre as mais baratas:")
print(pct_barata.round(1))

fig, ax = plt.subplots(1, 3, figsize=(17, 4.8))

# Gráfico 1: boxplot dos preços de cada loja (sem outliers extremos)
sns.boxplot(data=tres[lojas].rename(columns=nomes), showfliers=False, ax=ax[0], palette=["#00408e", "#2e2d2d", "#8e44ad"])
ax[0].set_title("Distribuição dos preços (mesmos jogos)", pad=20)
ax[0].set_ylabel("Preço (R$)")

# Gráfico 2: barras com  a % de jogos em que cada loja é a mais barata
pct_barata.plot(kind="bar", ax=ax[1], color=["#00408e", "#2e2d2d", "#8e44ad"], rot=0)
ax[1].set_title("% de jogos em que a loja está entre as mais baratas", pad=20)
ax[1].set_ylabel("% dos jogos")
ax[1].set_ylim(0, 100)

# Gráfico 3: dispersão do preço da Steam (x) contra Epic e GOG (y); pontos abaixo da linha = mais barato que a Steam
sns.scatterplot(x=tres["p_steam"], y=tres["p_epic"], alpha=0.5, label="Epic", ax=ax[2], color="#000000")
sns.scatterplot(x=tres["p_steam"], y=tres["p_gog"], alpha=0.5, label="GOG", ax=ax[2], color="#8e44ad")
# Linha vermelha tracejada: onde o preço seria igual ao da Steam
ax[2].plot([0, 230], [0, 230], "r--", label="Preço igual ao da Steam")
ax[2].set_title("Preço na Steam x preço na Epic e na GOG", pad=20)
ax[2].set_xlabel("Preço na Steam (R$)")
ax[2].set_ylabel("Preço na outra loja (R$)")
ax[2].legend()

plt.tight_layout()
plt.show()