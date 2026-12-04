// Gráfico evolutivo (Chart.js): peso e % de gordura por medição,
// com linhas tracejadas para as metas ativas.
(function () {
    const dadosEl = document.getElementById("dados-evolucao");
    const canvas = document.getElementById("grafico-evolucao");
    if (!dadosEl || !canvas || typeof Chart === "undefined") return;

    const dados = JSON.parse(dadosEl.textContent);
    const botoes = document.querySelectorAll("[data-filtro-periodicidade]");
    let grafico = null;

    const COR_PESO = "#14573a";
    const COR_GORDURA = "#2aa198";
    const COR_META = "#c77d00";

    function medicoesFiltradas(periodicidade) {
        return dados.medicoes.filter(
            m => periodicidade === "todos" || m.periodicidade === periodicidade
        );
    }

    function configurar(periodicidade) {
        const pontos = medicoesFiltradas(periodicidade);

        const datasets = [
            {
                label: "Peso (kg)",
                data: pontos.map(m => m.peso),
                borderColor: COR_PESO,
                backgroundColor: COR_PESO,
                yAxisID: "y",
                tension: 0.35,
                spanGaps: true,
            },
            {
                label: "% Gordura",
                data: pontos.map(m => m.gordura),
                borderColor: COR_GORDURA,
                backgroundColor: COR_GORDURA,
                yAxisID: "y1",
                tension: 0.35,
                spanGaps: true,
            },
        ];

        dados.metas.forEach(meta => {
            datasets.push({
                label: `Meta: ${meta.titulo} (${meta.tipo === "peso" ? "kg" : "%"} ${meta.valor})`,
                data: pontos.map(() => meta.valor),
                borderColor: COR_META,
                borderDash: [6, 6],
                borderWidth: 2,
                pointRadius: 0,
                fill: false,
                yAxisID: meta.tipo === "peso" ? "y" : "y1",
            });
        });

        return {
            type: "line",
            data: { labels: pontos.map(m => m.rotulo), datasets },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                interaction: { mode: "index", intersect: false },
                plugins: {
                    legend: { position: "bottom", labels: { boxWidth: 12 } },
                },
                scales: {
                    y: {
                        type: "linear",
                        position: "left",
                        title: { display: true, text: "Peso (kg)" },
                    },
                    y1: {
                        type: "linear",
                        position: "right",
                        title: { display: true, text: "% Gordura" },
                        grid: { drawOnChartArea: false },
                    },
                },
            },
        };
    }

    function desenhar(periodicidade) {
        if (grafico) grafico.destroy();
        grafico = new Chart(canvas, configurar(periodicidade));
    }

    botoes.forEach(botao => {
        botao.addEventListener("click", () => {
            botoes.forEach(b => {
                const ativo = b === botao;
                b.classList.toggle("ativo", ativo);
                b.setAttribute("aria-pressed", String(ativo));
            });
            desenhar(botao.dataset.filtroPeriodicidade);
        });
    });

    desenhar("todos");
})();
