document.addEventListener("DOMContentLoaded", () => {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const semMovimento = matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ---- tutor -> pets do tutor (agendamentos) ---- */
  const t = $("#tutor-select"), p = $("#pet-select");
  if (t && p) {
    const opts = $$("option[data-tutor]", p);
    t.addEventListener("change", () => {
      opts.forEach((o) => (o.hidden = !!t.value && o.dataset.tutor !== t.value));
      p.value = "";
      p.options[0].textContent = t.value ? "Selecione o pet" : "Selecione o tutor primeiro";
    });
  }

  /* ---- máscara de CPF ---- */
  $$('input[name="cpf"]').forEach((i) =>
    i.addEventListener("input", () => {
      let v = i.value.replace(/\D/g, "").slice(0, 11);
      v = v.replace(/(\d{3})(\d)/, "$1.$2").replace(/(\d{3})(\d)/, "$1.$2").replace(/(\d{3})(\d{1,2})$/, "$1-$2");
      i.value = v;
    }),
  );

  /* ---- datas por extenso ---- */
  const longa = new Intl.DateTimeFormat("pt-BR", { weekday: "long", day: "numeric", month: "long" });
  const paraData = (s) => { const [a, m, d] = s.slice(0, 10).split("-").map(Number); return new Date(a, m - 1, d); };
  const agora = new Date();
  const hojeStr = `${agora.getFullYear()}-${String(agora.getMonth() + 1).padStart(2, "0")}-${String(agora.getDate()).padStart(2, "0")}`;
  const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
  $$("[data-hoje]").forEach((el) => (el.textContent = cap(longa.format(new Date()))));
  // saudação pela hora do aparelho: bom dia até 12h, boa tarde até 18h, boa noite depois
  const h = agora.getHours();
  $$("[data-saudacao]").forEach((el) => (el.textContent = h < 5 ? "Boa noite" : h < 12 ? "Bom dia" : h < 18 ? "Boa tarde" : "Boa noite"));
  $$("[data-dia]").forEach((el) => {
    const d = el.dataset.dia;
    if (!/^\d{4}-\d{2}-\d{2}$/.test(d)) return;
    el.textContent = d === hojeStr ? "Hoje, " + longa.format(paraData(d)).split(", ")[1] : cap(longa.format(paraData(d)));
  });

  /* ---- editar tutor ---- */
  $$("details.editar").forEach((det) => {
    const form = det.closest("li").querySelector(".editar-form");
    det.addEventListener("toggle", () => {
      form.hidden = !det.open;
      if (det.open) form.querySelector("input").focus();
    });
  });

  /* ---- foto do acompanhamento: mostra a prévia antes de enviar ---- */
  const fotoUp = $("#foto-up");
  if (fotoUp) {
    fotoUp.addEventListener("change", () => {
      const f = fotoUp.files[0], caixa = $(".envio"), texto = $("#foto-texto");
      caixa.querySelector("img")?.remove();
      if (!f) return;
      const img = document.createElement("img");
      img.alt = "Prévia da foto escolhida";
      img.src = URL.createObjectURL(f);
      caixa.prepend(img);
      texto.innerHTML = `${f.name.length > 28 ? f.name.slice(0, 25) + "…" : f.name}<small>${(f.size / 1048576).toFixed(1).replace(".", ",")} MB. Toque para trocar</small>`;
      if (f.size > 6 * 1048576) texto.innerHTML = "Foto grande demais<small>Escolha uma de até 6 MB</small>";
    });
  }

  /* ---- serviços: abrir um cartão para editar ---- */
  const svcNovo = $("#svc-novo"), svcVer = $("#svc-ver");
  if (svcNovo && svcVer) {
    const cartoes = $$(".svc");
    const svcMostrarNovo = () => {
      cartoes.forEach((c) => c.removeAttribute("aria-current"));
      svcVer.hidden = true; svcNovo.hidden = false;
      $("#n-nome").focus();
    };
    const svcAbrir = (c) => {
      const d = c.dataset;
      cartoes.forEach((x) => x.toggleAttribute("aria-current", x === c));
      c.setAttribute("aria-current", "true");
      $("#sv-nome").textContent = d.nome;
      $("#sv-resumo").textContent = `R$ ${d.preco}, ${d.duracao} min`;
      const usos = Number(d.usos);
      $("#sv-usos").textContent = usos ? `Usado em ${usos} ${usos === 1 ? "agendamento" : "agendamentos"}` : "Ainda não foi agendado";
      $("#e-nome").value = d.nome;
      $("#e-desc").value = d.descricao;
      $("#e-preco").value = d.preco;
      $("#e-dur").value = d.duracao;
      $$('#sv-form input[name="modalidade"]').forEach((r) => (r.checked = r.value === d.modalidade));
      $("#sv-form").action = d.editar;
      $("#sv-desativar").action = d.ativoUrl;
      svcNovo.hidden = true; svcVer.hidden = false;
      if (matchMedia("(max-width: 1180px)").matches) $("#painel-svc").scrollIntoView({ behavior: semMovimento ? "auto" : "smooth" });
    };
    cartoes.forEach((c) => c.querySelector(".abrir").addEventListener("click", () => svcAbrir(c)));
    $$("[data-novo]").forEach((b) => b.addEventListener("click", svcMostrarNovo));
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !svcVer.hidden) svcMostrarNovo(); });
    const abrirSvc = new URLSearchParams(location.search).get("abrir");
    const alvoSvc = abrirSvc && cartoes.find((c) => c.dataset.id === abrirSvc);
    if (alvoSvc) svcAbrir(alvoSvc);
  }

  /* ---- Vitality em Casa: avisa conflito do profissional antes de enviar ---- */
  const dadosCasa = $("#agenda-casa");
  if (dadosCasa) {
    const DESLOC = 30;
    const agendaCasa = JSON.parse(dadosCasa.textContent);
    const sv = $("#servico-casa"), pr = $("#prof-casa"), dh = $("#dh-casa"), ef = $("#casa-efeito"), ok = $("#casa-ok");
    const quando = (s) => new Date(s.replace(" ", "T").slice(0, 16));
    const checarCasa = () => {
      const dur = Number(sv.selectedOptions[0]?.dataset.duracao || 0);
      if (!pr.value || !dh.value || !dur) { ef.hidden = true; ok.textContent = "Marcar visita"; return; }
      const ini = quando(dh.value), fim = new Date(+ini + (dur + DESLOC) * 60000);
      const choque = agendaCasa.find((v) => {
        if (String(v.profissional_id) !== pr.value) return false;
        const vi = quando(v.data_hora), vf = new Date(+vi + (v.duracao_min + DESLOC) * 60000);
        return ini < vf && vi < fim;
      });
      const nomePr = pr.selectedOptions[0].textContent;
      ef.hidden = false;
      if (choque) {
        ef.className = "efeito ruim";
        ef.textContent = `${nomePr} já tem visita com ${choque.pet} às ${choque.data_hora.slice(11, 16)}. Contando o serviço e 30 min de deslocamento, não dá tempo. Troque o horário ou o profissional.`;
        ok.disabled = true;
      } else {
        const h = (d) => d.toTimeString().slice(0, 5);
        ef.className = "efeito ok";
        ef.textContent = `${nomePr} fica ocupado das ${h(ini)} às ${h(new Date(+ini + dur * 60000))}, e livre para a próxima casa às ${h(fim)}.`;
        ok.disabled = false;
      }
      ok.textContent = choque ? "Horário ocupado" : `Marcar visita às ${dh.value.slice(11, 16)}`;
    };
    [sv, pr, dh].forEach((el) => el.addEventListener("input", checarCasa));
    checarCasa();
  }

  /* ---- agenda: ficha + remarcar ---- */
  const painel = $("#painel");
  const novo = $("#modo-novo"), ver = $("#modo-ver");
  if (!painel || !novo || !ver) return;
  const itens = $$(".ag-item");
  const hora = (s) => s.slice(11, 16);
  const fmtDH = (s) => `${cap(longa.format(paraData(s)))}, ${hora(s)}`;

  function trocar(fn) {
    const els = $$(".troca", ver);
    if (semMovimento || ver.hidden) { fn(); return; }
    els.forEach((e) => e.classList.add("sai"));
    setTimeout(() => { fn(); els.forEach((e) => e.classList.remove("sai")); }, 140);
  }
  function mostrarNovo() {
    itens.forEach((i) => i.removeAttribute("aria-current"));
    ver.hidden = true; novo.hidden = false;
    $("#tutor-select")?.focus();
  }
  function abrir(li) {
    itens.forEach((i) => i.toggleAttribute("aria-current", i === li));
    li.setAttribute("aria-current", "true");
    const d = li.dataset;
    trocar(() => {
      const pl = $("#v-plaq");
      pl.textContent = d.pet.charAt(0);
      // mesma conta do filtro Jinja `cor` (soma dos códigos % 6 + 1): o pet mantém a cor em todas as telas
      pl.className = "plaq g c" + (([...d.pet].reduce((s, ch) => s + ch.codePointAt(0), 0) % 6) + 1);
      $("#v-pet").textContent = d.pet;
      $("#v-especie").textContent = d.especie;
      $("#v-tutor").textContent = "Tutor: " + d.tutor;
      $("#v-motivo").textContent = d.motivo || "Não informado";
      $("#v-quando").textContent = fmtDH(d.dh);
      $("#v-status").textContent = d.status;
      $("#v-onde").textContent = d.onde || "Na loja";
      $("#v-preco").textContent = d.preco;
      $("#v-preco-l").hidden = !d.preco;
    });
    const form = $("#v-form");
    form.hidden = d.remarca === "0";
    $("#v-fechado").hidden = d.remarca !== "0";
    form.action = d.url;
    form.dataset.id = d.id;
    const dh = $("#v-dh");
    dh.value = d.dh.slice(0, 16).replace(" ", "T");
    dh.dataset.original = dh.value;
    checar(dh);
    novo.hidden = true; ver.hidden = false;
    if (matchMedia("(max-width: 1180px)").matches) painel.scrollIntoView({ behavior: semMovimento ? "auto" : "smooth" });
  }

  /* aviso de horário perto de outro atendimento (30 min) */
  function checar(input) {
    const ef = $("#" + input.dataset.conflito);
    const id = input.form.dataset.id;
    const ok = input.form.querySelector("#v-ok");
    const v = input.value;
    if (!v) { if (ef.id === "novo-efeito") ef.hidden = true; return; }
    const alvo = new Date(v);
    const perto = itens.find((i) => i.dataset.id !== id && i.dataset.status !== "Cancelado" &&
      Math.abs(new Date(i.dataset.dh.replace(" ", "T")) - alvo) < 30 * 60 * 1000);
    ef.hidden = false;
    if (ok && v === input.dataset.original) {
      ef.className = "efeito";
      ef.textContent = "Escolha o novo horário. A agenda avisa se já houver outro atendimento perto.";
      ok.disabled = true; ok.textContent = "Remarcar";
      return;
    }
    if (perto) {
      ef.className = "efeito ruim";
      ef.textContent = `Já existe ${perto.dataset.pet} às ${hora(perto.dataset.dh)} nesse dia. Confira se a equipe consegue atender os dois.`;
    } else {
      ef.className = "efeito ok";
      ef.textContent = `${fmtDH(v.replace("T", " "))}. Nenhum outro atendimento perto desse horário.`;
    }
    if (ok) { ok.disabled = false; ok.textContent = perto ? "Remarcar mesmo assim" : `Remarcar para ${hora(v.replace("T", " "))}`; }
  }

  itens.forEach((li) => li.querySelector(".abrir").addEventListener("click", () => abrir(li)));
  $$("[data-novo]").forEach((b) => b.addEventListener("click", mostrarNovo));
  $$("[data-conflito]").forEach((i) => i.addEventListener("input", () => checar(i)));
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !ver.hidden) mostrarNovo(); });

  const abrirId = new URLSearchParams(location.search).get("abrir");
  const alvo = abrirId && itens.find((i) => i.dataset.id === abrirId);
  if (alvo) { abrir(alvo); alvo.scrollIntoView({ block: "center" }); }
});

// Concluir: retorno imediato no botão enquanto a página envia
document.querySelectorAll('form input[name="status"][value="Concluído"]').forEach((i) =>
  i.form.addEventListener("submit", () => { const b = i.form.querySelector("button"); if (b) { b.classList.add("concluindo"); b.lastChild.textContent = "Concluindo"; } }),
);

// Ctrl K (ou Cmd K) leva o cursor para a busca de tutor, em qualquer tela
document.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
    const campo = document.querySelector(".procura input, .busca input");
    if (campo) { e.preventDefault(); campo.focus(); campo.select(); }
  }
});

// Ficha do pet: filtro do histórico (tudo, loja, em casa)
document.querySelectorAll(".filtro-hist button").forEach((b, _, todos) => {
  b.addEventListener("click", () => {
    todos.forEach((x) => x.setAttribute("aria-pressed", x === b));
    document.querySelectorAll(".h-marco").forEach((m) => {
      m.hidden = b.dataset.f !== "todos" && !m.classList.contains(b.dataset.f);
    });
  });
});

// Mês curto ("dez") nos marcos do histórico
document.querySelectorAll("[data-mes]").forEach((el) => {
  const [a, m, d] = el.dataset.mes.split("-").map(Number);
  const mes = new Intl.DateTimeFormat("pt-BR", { month: "short" }).format(new Date(a, m - 1, d)).replace(".", "");
  el.textContent = a === new Date().getFullYear() ? mes : `${mes} ${a}`;
});

// Rota do dia no celular: rola até a hora atual
const rolarDia = document.querySelector(".rolar-dia");
const agoraLinha = rolarDia && rolarDia.querySelector(".agora");
if (rolarDia && agoraLinha && rolarDia.scrollWidth > rolarDia.clientWidth) {
  rolarDia.scrollLeft = Math.max(0, agoraLinha.offsetLeft - rolarDia.clientWidth / 2);
}

/* ---- Hoje: lista do dia e rotas andam juntas ---- */
const painelDia = document.querySelector(".painel-dia");
if (painelDia) {
  const todos = (s) => [...document.querySelectorAll(s)];
  const seleciona = (id) => {
    todos(".dia-lista li[data-id], .parada").forEach((el) => el.classList.toggle("sel", el.dataset.id === id));
    todos(".dia-lista a[data-seleciona]").forEach((a) =>
      a.dataset.seleciona === id ? a.setAttribute("aria-current", "true") : a.removeAttribute("aria-current"));
    todos(".cartao").forEach((c) => (c.hidden = c.dataset.cartao !== id));
    arrumaRotulos();
    // uma coluna: o destaque fica acima da fila; se saiu da tela, sobe até ele
    const c = document.querySelector(`.cartao[data-cartao="${id}"]`);
    if (c && matchMedia("(max-width: 1180px)").matches && c.getBoundingClientRect().top < 0)
      c.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" });
  };
  painelDia.addEventListener("click", (e) => {
    const a = e.target.closest("a[data-seleciona]");
    if (!a || e.ctrlKey || e.metaKey || e.shiftKey) return;
    const li = a.closest("li");
    if (li.classList.contains("sel")) return; // segundo clique abre a ficha
    e.preventDefault();
    seleciona(a.dataset.seleciona);
  });
  todos(".filtros button").forEach((b) =>
    b.addEventListener("click", () => {
      todos(".filtros button").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
      const f = b.dataset.filtro;
      const mostra = (el) => f === "tudo" || (f === "casa" && el.dataset.tipo === "casa") ||
        (f === "loja" && el.dataset.tipo === "loja") || f === "rota:" + el.dataset.rota;
      // o que volta a aparecer entra de leve (classe .volta), para o olho ver o que mudou
      const muda = (el, esconde) => {
        if (el.hidden && !esconde) { el.classList.remove("volta"); void el.offsetWidth; el.classList.add("volta"); }
        el.hidden = esconde;
      };
      todos(".dia-lista li[data-id]").forEach((li) => muda(li, !mostra(li)));
      todos(".rota-linha").forEach((r) => muda(r, !(f === "tudo" || f === r.dataset.tipo || f === "rota:" + r.dataset.rota)));
      const visivel = todos(".dia-lista li[data-id]").find((li) => !li.hidden);
      if (visivel && !todos(".dia-lista li.sel").some((li) => !li.hidden)) seleciona(visivel.dataset.id);
      arrumaRotulos();
    }),
  );

  /* rótulos da trilha não se atropelam: trecho curto esconde o "livre"; parada colada tira o nome,
     depois desce uma linha e, em último caso, some (o horário fica no title e na lista) */
  const arrumaRotulos = () => {
    todos(".trecho em").forEach((em) => {
      em.classList.remove("oculto");
      em.classList.toggle("oculto", em.offsetWidth > em.parentElement.offsetWidth - 8);
    });
    todos(".rota-linha:not([hidden]) .trilho").forEach((tr) => {
      const linhas = [[], []]; // caixas já ocupadas em cima e embaixo
      const livres = [...tr.querySelectorAll(".trecho em:not(.oculto)")].map((e) => e.getBoundingClientRect());
      const bate = (b, lista) => lista.some((o) => b.left < o.right + 6 && o.left < b.right + 6 && b.top < o.bottom && o.top < b.bottom);
      tr.querySelectorAll(".p-txt").forEach((t) => {
        t.classList.remove("so-hora", "baixo", "oculto");
        const tenta = () => bate(t.getBoundingClientRect(), linhas[t.classList.contains("baixo") ? 1 : 0].concat(livres));
        if (tenta()) t.classList.add("so-hora");
        if (tenta()) t.classList.add("baixo");
        if (tenta()) { t.classList.add("oculto"); return; }
        linhas[t.classList.contains("baixo") ? 1 : 0].push(t.getBoundingClientRect());
      });
    });
  };
  /* "agora" na linha das horas (8h às 19h): uma linha de sol atravessa as rotas */
  const eixo = document.querySelector(".eixo");
  const agoraH = new Date(), x = ((agoraH.getHours() + agoraH.getMinutes() / 60) - 8) / 11 * 100;
  if (eixo && x > 0 && x < 100) {
    const rot = document.createElement("span");
    rot.className = "agora-rot"; rot.textContent = "agora"; rot.style.left = x + "%";
    eixo.insertBefore(rot, eixo.lastElementChild); // 8h e 19h continuam primeiro e último
    // a pílula "agora" esconde o rótulo de hora que ficaria por baixo dela
    eixo.querySelectorAll("span:not(.agora-rot)").forEach((s) => { s.style.visibility = Math.abs(parseFloat(s.style.left) - x) < 6.5 ? "hidden" : ""; });
    todos(".trilho").forEach((tr) => { const l = document.createElement("span"); l.className = "agora-linha"; l.style.left = x + "%"; tr.prepend(l); });
  }
  arrumaRotulos();
  let espera;
  addEventListener("resize", () => { clearTimeout(espera); espera = setTimeout(arrumaRotulos, 120); });
  document.fonts?.ready.then(arrumaRotulos);
}

/* ---- celular: menu "Mais" da barra de baixo fecha com Esc, com toque fora ou ao escolher ---- */
const mais = document.querySelector(".mais");
if (mais) {
  document.addEventListener("click", (e) => { if (mais.open && !mais.contains(e.target)) mais.open = false; });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && mais.open) { mais.open = false; mais.querySelector("summary").focus(); }
  });
}

/* ---- valores em reais sobem de 0 até o total ao abrir a tela ---- */
(() => {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const real = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
  document.querySelectorAll(".preco[data-conta]").forEach((el) => {
    const alvo = parseFloat(el.dataset.conta);
    if (!(alvo > 0)) return;
    const final = el.textContent, dur = 900, t0 = performance.now();
    el.classList.add("contando");
    const passo = (t) => {
      const p = Math.min(1, (t - t0) / dur), suave = 1 - Math.pow(1 - p, 3);
      el.textContent = real.format(alvo * suave).replace(/\u00a0/g, " ");
      if (p < 1) requestAnimationFrame(passo);
      else { el.textContent = final; el.classList.remove("contando"); }
    };
    requestAnimationFrame(passo);
  });
})();
