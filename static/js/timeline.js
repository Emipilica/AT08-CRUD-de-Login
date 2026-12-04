// Linha do tempo fotográfica: busca, ordenação e filtro por periodicidade.
(function () {
    const lista = document.getElementById("lista-timeline");
    if (!lista) return;

    const busca = document.getElementById("busca-timeline");
    const ordenacao = document.getElementById("ordenacao");
    const periodicidade = document.getElementById("filtro-periodicidade");
    const semResultados = document.getElementById("sem-resultados");
    const registros = Array.from(lista.querySelectorAll(".registro"));
    if (!registros.length) return;

    function atualizar() {
        const termo = busca.value.trim().toLowerCase();
        const periodo = periodicidade.value;
        const recentes = ordenacao.value === "recentes";

        registros.sort((a, b) => recentes
            ? b.dataset.data.localeCompare(a.dataset.data)
            : a.dataset.data.localeCompare(b.dataset.data));

        let visiveis = 0;
        registros.forEach(registro => {
            const combina =
                (periodo === "todas" || registro.dataset.periodicidade === periodo) &&
                (!termo || registro.dataset.busca.includes(termo));

            registro.hidden = !combina;
            if (combina) visiveis++;
            lista.appendChild(registro);
        });

        semResultados.hidden = visiveis > 0;
    }

    [busca, ordenacao, periodicidade].forEach(campo => {
        campo.addEventListener("input", atualizar);
        campo.addEventListener("change", atualizar);
    });
})();
