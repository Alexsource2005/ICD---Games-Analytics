# Pergunta 4.3: Existe diferença significativa nos preços praticados entre Steam, Epic Games e GOG para os mesmos jogos?

# Lista as colunas de preço e define como cada loja aparece nos gráficos
lojas = ["p_steam", "p_epic", "p_gog"]
nomes = {"p_steam": "Steam", "p_epic": "Epic", "p_gog": "GOG"}

# Mantém só os jogos que têm preço nas 3 lojas (dropna remove quem não está em alguma delas)
tres = df[["Jogo"] + lojas].dropna()
# Remove jogos gratuitos (preço 0), pois não faz sentido comparar preço de jogo grátis
tres = tres[(tres[lojas] > 0).all(axis=1)].copy()
# Mostra quantos jogos entraram na comparação
print("Jogos com preço pago nas 3 lojas:", len(tres))
# Mostra estatísticas descritivas dos preços de cada loja
print(tres[lojas].describe().round(2))

# Teste de Friedman: compara 3 grupos pareados (o mesmo jogo nas 3 lojas). H0 = os preços são iguais nas 3 lojas
est, p_fried = stats.friedmanchisquare(tres["p_steam"], tres["p_epic"], tres["p_gog"])
# Mostra o p-valor do teste
print(f"Friedman: p-valor = {p_fried:.3g}")

# Cria uma lista para guardar o resultado de cada comparação par a par
resultados = []
# Para cada par de lojas...
for a, b in [("p_steam", "p_epic"), ("p_steam", "p_gog"), ("p_epic", "p_gog")]:
    # ...calcula a diferença de preço em reais (primeira loja menos a segunda), jogo a jogo
    dif = tres[a] - tres[b]
    # ...aplica o teste de Wilcoxon pareado (H0 = mediana da diferença é 0)
    _, p_par = stats.wilcoxon(tres[a], tres[b])
    # ...guarda o resumo; o p-valor é multiplicado por 3 (correção de Bonferroni, por serem 3 testes)
    resultados.append({
        "Comparação": f"{nomes[a]} - {nomes[b]}",
        "Mediana da diferença (R$)": dif.median(),
        "% de jogos com preço igual": (dif == 0).mean() * 100,
        "p-valor (Bonferroni)": min(p_par * 3, 1),
    })
# Mostra a tabela com os resultados
display(pd.DataFrame(resultados).round({"Mediana da diferença (R$)": 2, "% de jogos com preço igual": 1}))

# Descobre, para cada jogo, o menor preço entre as 3 lojas
menor = tres[lojas].min(axis=1)
# Calcula, para cada loja, a % de jogos em que ela tem o menor preço (empates contam para todas)
pct_barata = pd.Series({nomes[c]: (tres[c] == menor).mean() * 100 for c in lojas})
# Mostra a porcentagem de jogos em que cada loja está entre as mais baratas
print("% de jogos em que a loja está entre as mais baratas:")
print(pct_barata.round(1))

# Cria a figura com 3 gráficos lado a lado
fig, ax = plt.subplots(1, 3, figsize=(17, 4.8))

# Gráfico 1: boxplot dos preços de cada loja (sem outliers extremos)
sns.boxplot(data=tres[lojas].rename(columns=nomes), showfliers=False, ax=ax[0], color=["#00408e", "#2e2d2d", "#8e44ad"])
ax[0].set_title("Distribuição dos preços (mesmos jogos)")
ax[0].set_ylabel("Preço (R$)")

# Gráfico 2: barras com a % de jogos em que cada loja é a mais barata
pct_barata.plot(kind="bar", ax=ax[1], palette=["#00408e", "#2e2d2d", "#8e44ad"], rot=0)
ax[1].set_title("% de jogos em que a loja está entre as mais baratas")
ax[1].set_ylabel("% dos jogos")
ax[1].set_ylim(0, 100)

# Gráfico 3: dispersão do preço da Steam (x) contra Epic e GOG (y); pontos abaixo da linha = mais barato que a Steam
sns.scatterplot(x=tres["p_steam"], y=tres["p_epic"], alpha=0.5, label="Epic", ax=ax[2], color= "#000000")
sns.scatterplot(x=tres["p_steam"], y=tres["p_gog"], alpha=0.5, label="GOG", ax=ax[2], color="#8e44ad")
# Linha vermelha tracejada: onde o preço seria igual ao da Steam
ax[2].plot([0, 230], [0, 230], "r--", label="Preço igual ao da Steam")
ax[2].set_title("Preço na Steam vs preço na Epic e na GOG")
ax[2].set_xlabel("Preço na Steam (R$)")
ax[2].set_ylabel("Preço na outra loja (R$)")
ax[2].legend()

# Ajusta o espaçamento e exibe
plt.tight_layout()
plt.show()