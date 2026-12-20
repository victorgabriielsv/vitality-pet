/* Área do tutor: máscara de CPF, datas por extenso e o agendamento em passos. */
document.addEventListener("DOMContentLoaded", () => {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
  const paraData = (s) => { const [a, m, d] = s.slice(0, 10).split("-").map(Number); return new Date(a, m - 1, d); };
  const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  const longa = new Intl.DateTimeFormat("pt-BR", { weekday: "long", day: "numeric", month: "long" });
  const mesCurto = new Intl.DateTimeFormat("pt-BR", { month: "short" });

  $$('input[name="cpf"]').forEach((i) => i.addEventListener("input", () => {
    let v = i.value.replace(/\D/g, "").slice(0, 11);
    v = v.replace(/(\d{3})(\d)/, "$1.$2").replace(/(\d{3})(\d)/, "$1.$2").replace(/(\d{3})(\d{1,2})$/, "$1-$2");
    i.value = v;
  }));

  const hojeStr = iso(new Date());
  const amanhaStr = iso(new Date(Date.now() + 864e5));
  $$("[data-dia]").forEach((el) => {
    const d = el.dataset.dia;
    if (!/^\d{4}-\d{2}-\d{2}$/.test(d)) return;
    el.textContent = d === hojeStr ? "hoje" : d === amanhaStr ? "amanhã" : longa.format(paraData(d));
  });
  $$("[data-mes]").forEach((el) => (el.textContent = mesCurto.format(paraData(el.dataset.mes)).replace(".", "")));

  /* ---- agendar ---- */
  const form = $("#agendar");
  if (!form) return;
  const diasBox = $("#dias"), horasBox = $("#horas"), resumo = $("#resumo-agenda"), ok = $("#confirmar");
  const endereco = $("#campo-endereco"), ondeDica = $("#onde-dica");
  const escolhido = (nome) => $(`input[name="${nome}"]:checked`, form);

  // próximos 14 dias como fichas
  const semana = new Intl.DateTimeFormat("pt-BR", { weekday: "short" });
  for (let i = 0; i < 14; i++) {
    const d = new Date(); d.setHours(0, 0, 0, 0); d.setDate(d.getDate() + i);
    const domingo = d.getDay() === 0;
    const rot = i === 0 ? "Hoje" : i === 1 ? "Amanhã" : cap(semana.format(d).replace(".", ""));
    diasBox.insertAdjacentHTML("beforeend",
      `<label class="t-dia${domingo ? " fechado" : ""}"><input type="radio" name="dia" value="${iso(d)}" ${domingo ? "disabled" : ""} required>
        <small>${rot}</small><b>${d.getDate()}</b><small>${domingo ? "fechado" : mesCurto.format(d).replace(".", "")}</small></label>`);
  }

  function ajustarOnde() {
    const s = escolhido("servico_id");
    const mod = s ? s.dataset.modalidade : "ambos";
    const loja = $('input[name="modalidade"][value="loja"]'), casa = $('input[name="modalidade"][value="casa"]');
    loja.disabled = mod === "casa"; casa.disabled = mod === "loja";
    if (loja.disabled) casa.checked = true;
    if (casa.disabled) loja.checked = true;
    ondeDica.hidden = mod === "ambos" || !s;
    ondeDica.textContent = mod === "loja" ? `${s?.dataset.nome} é feito só na loja.` : `${s?.dataset.nome} é feito só em casa.`;
    endereco.hidden = !casa.checked;
    $("#endereco").required = casa.checked;
  }

  let pedido = 0;
  async function carregarHoras() {
    const s = escolhido("servico_id"), d = escolhido("dia"), m = escolhido("modalidade");
    if (!s || !d) { atualizarResumo(); return; }
    const meu = ++pedido;
    horasBox.innerHTML = '<p class="dica">Procurando horários livres…</p>';
    const url = `${form.dataset.api}?servico_id=${s.value}&modalidade=${m.value}&dia=${d.value}`;
    try {
      const r = await fetch(url, { headers: { Accept: "application/json" } });
      const j = await r.json();
      if (meu !== pedido) return;
      horasBox.innerHTML = j.horarios.length
        ? j.horarios.map((h) => `<label class="t-hora"><input type="radio" name="hora" value="${h}" required>${h}</label>`).join("")
        : `<p class="dica">${j.motivo || "Sem horários livres nesse dia."}</p>`;
    } catch {
      horasBox.innerHTML = '<p class="dica">Não deu para carregar os horários. Confira a internet e tente de novo.</p>';
    }
    atualizarResumo();
  }

  function atualizarResumo() {
    const p = escolhido("pet_id"), s = escolhido("servico_id"), d = escolhido("dia"), h = escolhido("hora"), m = escolhido("modalidade");
    const pronto = p && s && d && h && (m.value === "loja" || $("#endereco").value.trim());
    ok.disabled = !pronto;
    if (!s || !d || !h) { resumo.textContent = "Falta escolher o serviço, o dia e o horário."; return; }
    const nomePet = p.dataset.nome;
    const dia = d.value === hojeStr ? "hoje" : longa.format(paraData(d.value));
    resumo.innerHTML = `<b>${s.dataset.nome} para ${nomePet}</b>, ${dia}, às ${h.value}, ${m.value === "casa" ? "em casa" : "na loja"}. ${s.dataset.preco}.`;
    ok.textContent = m.value === "casa" && !$("#endereco").value.trim() ? "Falta o endereço" : "Confirmar agendamento";
  }

  form.addEventListener("change", (e) => {
    if (e.target.name === "servico_id") ajustarOnde();
    if (e.target.name === "modalidade") ajustarOnde();
    if (["servico_id", "modalidade", "dia"].includes(e.target.name)) carregarHoras();
    else atualizarResumo();
  });
  $("#endereco").addEventListener("input", atualizarResumo);
  form.addEventListener("submit", () => { ok.disabled = true; ok.textContent = "Agendando…"; });
  ajustarOnde();
});
