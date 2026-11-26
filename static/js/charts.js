/* =====================================================================
   charts.js - Chart.js helpers for the admin dashboard & doctor earnings.

   Design rules (validated reference palette):
   * one series per chart -> single blue (--viz-series-1), no legend box;
     the card title names the series
   * thin marks: 2px lines, bars <= 28px thick with 4px rounded ends
   * recessive grid/axes; text in secondary ink, never in series colour
   * hover tooltips on every mark; a "Table" toggle shows the same data
   * colours are read from CSS variables, so dark mode gets its own
     validated steps; charts re-render on the "themechange" event
   Usage: <canvas data-chart="line|bar|hbar" data-labels='[...]'
                  data-values='[...]' data-format="inr|count"></canvas>
   ===================================================================== */
(function () {
    "use strict";
    if (!window.Chart) return;

    const css = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    const inr = v => "₹" + Number(v).toLocaleString("en-IN", { maximumFractionDigits: 0 });
    const charts = [];

    function build(canvas) {
        const type = canvas.dataset.chart;
        const labels = JSON.parse(canvas.dataset.labels || "[]");
        const values = JSON.parse(canvas.dataset.values || "[]");
        const fmt = canvas.dataset.format === "inr" ? inr : v => Number(v).toLocaleString("en-IN");
        const series = css("--viz-series-1"), grid = css("--viz-grid"), axis = css("--viz-axis"), text = css("--viz-text");
        const horizontal = type === "hbar";

        const dataset = {
            data: values,
            label: canvas.dataset.series || "Value",
            borderColor: series,
            backgroundColor: type === "line" ? series + "22" : series,
        };
        if (type === "line") {
            Object.assign(dataset, { borderWidth: 2, tension: 0.3, fill: true, pointRadius: 0,
                pointHoverRadius: 5, pointHitRadius: 12, pointBackgroundColor: series });
        } else {
            Object.assign(dataset, { borderRadius: 4, borderSkipped: "start", maxBarThickness: 28, categoryPercentage: 0.7 });
        }

        const valueAxis = {
            beginAtZero: true,
            grid: { color: grid, drawTicks: false },
            border: { display: false },
            ticks: { color: text, padding: 8, precision: 0, callback: v => fmt(v) },
        };
        const categoryAxis = {
            grid: { display: false },
            border: { color: axis },
            ticks: { color: text, padding: 6, autoSkip: true, maxRotation: 0, maxTicksLimit: horizontal ? 10 : 8 },
        };

        return new Chart(canvas, {
            type: type === "line" ? "line" : "bar",
            data: { labels, datasets: [dataset] },
            options: {
                indexAxis: horizontal ? "y" : "x",
                responsive: true,
                maintainAspectRatio: false,
                interaction: { mode: "index", intersect: false },
                plugins: {
                    legend: { display: false },          // single series: the card title names it
                    tooltip: {
                        backgroundColor: css("--surface"), titleColor: css("--ink"), bodyColor: css("--ink"),
                        borderColor: grid, borderWidth: 1, padding: 10, displayColors: false,
                        callbacks: { label: ctx => `${dataset.label}: ${fmt(ctx.parsed[horizontal ? "x" : "y"])}` },
                    },
                },
                scales: horizontal ? { x: valueAxis, y: categoryAxis } : { x: categoryAxis, y: valueAxis },
                animation: { duration: 700 },
            },
        });
    }

    function renderAll() {
        charts.splice(0).forEach(c => c.destroy());
        document.querySelectorAll("canvas[data-chart]").forEach(c => charts.push(build(c)));
    }

    document.addEventListener("DOMContentLoaded", renderAll);
    document.addEventListener("themechange", () => { if (charts.length) renderAll(); });

    // "Chart / Table" toggle buttons: <button data-view-toggle="id">
    document.addEventListener("click", e => {
        const btn = e.target.closest("[data-view-toggle]");
        if (!btn) return;
        const wrap = document.getElementById(btn.dataset.viewToggle);
        const showTable = wrap.querySelector(".chart-box").classList.toggle("d-none");
        wrap.querySelector(".chart-table").classList.toggle("d-none", !showTable);
        btn.innerHTML = showTable ? '<i class="bi bi-bar-chart"></i> Chart' : '<i class="bi bi-table"></i> Table';
    });
})();
