#Pergunta: "Existe relação linear entre a popularidade de um jogo (estimativa de donos) e sua taxa de aprovação na Steam?"

q5 = df[["log_donos", "% Positivas Steam", "foi_gratis_epic"]].dropna()

# Regressão Linear Simples
slope, intercept, r_val, p_val, std_err = stats.linregress(q5["log_donos"], q5["% Positivas Steam"])
print(f"Equação: y = {intercept:.2f} + {slope:.2f} * log10(donos)")
print(f"r = {r_val:.4f} | R² = {r_val**2:.4f} | p = {p_val:.4g}")

# Gráfico de Dispersão com Reta de Regressão (regplot / hexbin para grande volume de pontos)
plt.figure(figsize=(10, 5.5))
plt.hexbin(q5["log_donos"], q5["% Positivas Steam"], gridsize=35, cmap="Blues", mincnt=1)
plt.colorbar(label="Quantidade de Jogos")

# Plota a linha da regressão linear por cima
x_vals = np.linspace(q5["log_donos"].min(), q5["log_donos"].max(), 100)
plt.plot(x_vals, intercept + slope * x_vals, color="red", lw=2.5,
         label=f"Regressão: y = {intercept:.1f} + {slope:.1f}x (r = {r_val:.2f})")

plt.title("Popularidade (Log10 Donos) vs. Aprovação na Steam (n = 18.405)")
plt.xlabel("Log10(Estimativa Média de Donos)")
plt.ylabel("% Avaliações Positivas na Steam")
plt.legend()
plt.tight_layout()
plt.show()