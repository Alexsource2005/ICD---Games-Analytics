# Pergunta: A Steam aplicar desconto simultâneo durante a gratuidade na Epic potencializa o 'efeito freebie' nas vendas?


# Selecionamos apenas as colunas de desconto na Steam e variação de vendas,
# removendo linhas com valores ausentes (.dropna()) para garantir que ambos os dados existam (n = 281).
q2 = df[["desconto_steam", "var_vendas"]].dropna().copy()
q2["Grupo"] = q2["desconto_steam"].apply(lambda x: "Com Desconto na Steam" if x > 0 else "Sem Desconto na Steam")

# Criamos uma variável categórica ("Grupo") para dividir os 281 jogos em dois cenários:
# - Jogos que receberam algum desconto na Steam durante a gratuidade na Epic (desconto_steam > 0)
# - Jogos que mantiveram seu preço cheio padrão na Steam (desconto_steam == 0)
print(q2.groupby("Grupo")["var_vendas"].describe())

grupo_com = q2[q2["desconto_steam"] > 0]["var_vendas"]
grupo_sem = q2[q2["desconto_steam"] == 0]["var_vendas"]

stat, p = stats.mannwhitneyu(grupo_com, grupo_sem)
print(f"Mann-Whitney U: stat = {stat}, p = {p:.4g}")

# Também podemos rodar o teste de Wilcoxon dentro de cada grupo isoladamente contra 0%
# para verificar se há crescimento significativo quando NÃO há desconto na Steam:
_, p_sem = stats.wilcoxon(grupo_sem)
_, p_com = stats.wilcoxon(grupo_com)
print(f"Wilcoxon contra 0% (Sem Desconto): p = {p_sem:.4g}")
print(f"Wilcoxon contra 0% (Com Desconto): p = {p_com:.4g}")

# Gráfico de barras com medianas + boxplot comparativo
fig, ax = plt.subplots(1, 2, figsize=(12, 4.5))

ordem_grupos = ["Sem Desconto na Steam", "Com Desconto na Steam"]
cores = ["#95a5a6", "#2ecc71"]
# Painel Esquerdo: Boxplot (sem outliers extremos)
sns.boxplot(
    data=q2,
    x="Grupo",
    y="var_vendas",
    hue="Grupo",
    order=ordem_grupos,
    palette=cores,
    showfliers=False,
    legend=False,
    ax=ax[0]
)
ax[0].axhline(0, color="red", ls="--", lw=1.2)
ax[0].set_title("Distribuição da Variação de Vendas (sem outliers)")
ax[0].set_ylabel("Variação de Vendas na Steam (%)")
ax[0].set_xlabel("")

# Painel Direito: Gráfico de Barras da Mediana com Intervalo de Confiança de 95%
sns.barplot(
    data=q2,
    x="Grupo",
    y="var_vendas",
    hue="Grupo",
    order=ordem_grupos,
    palette=cores,
    estimator="median",
    errorbar=("ci", 95),
    legend=False,
    ax=ax[1]
)
ax[1].axhline(0, color="red", ls="--", lw=1.2)
ax[1].set_title("Mediana da Variação de Vendas (IC 95%)")
ax[1].set_ylabel("Mediana da Variação (%)")
ax[1].set_xlabel("")
# Ajusta o limite superior do eixo Y para dar espaço aos rótulos de texto
ax[1].set_ylim(-15, 95)

# Adiciona o valor numérico da mediana diretamente sobre cada barra para facilitar a leitura
# (especialmente porque a mediana de +0,20% fica muito próxima da linha zero)
medianas = [grupo_sem.median(), grupo_com.median()]
posicoes_y = [15, 86]  # Altura do texto acima das barras de erro
for i, med in enumerate(medianas):
    ax[1].text(
        i, posicoes_y[i], f"+{med:.2f}%",
        ha="center", va="bottom", fontweight="bold", fontsize=11, color="#2c3e50"
    )

plt.tight_layout()
plt.show()