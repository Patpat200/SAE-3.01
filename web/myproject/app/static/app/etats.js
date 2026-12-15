(() => {
  const url = document.currentScript.dataset.url;
  const error = document.getElementById('erreur-etats');
  const connues = [...document.querySelectorAll('#detectees input[name="mac"]')].map(i => i.value).sort().join(',');

  function badge(element, label, active) {
    element.textContent = label;
    element.classList.toggle('is-active', active);
  }

  function update(card, state) {
    card.querySelector('[data-nom]').textContent = state.nom;
    card.querySelector('[data-mqtt-id]').textContent = state.identifiant_mqtt ?? '';
    const status = card.querySelector('[data-status]');
    status.className = `prise-status ${state.en_ligne ? (state.relais ? 'is-on' : 'is-off') : 'is-unknown'}`;
    badge(card.querySelector('[data-connection]'), state.en_ligne ? 'En ligne' : 'Hors ligne', state.en_ligne);
    card.querySelector('[data-power]').textContent = state.en_ligne ? (state.relais ? 'ALLUMÉE' : 'ÉTEINTE') : 'ÉTAT INCONNU';
    const detail = state.en_ligne
      ? (state.relais ? 'Relais fermé · sortie alimentée' : 'Relais ouvert · sortie coupée')
      : (state.derniere_vue ? `Dernier état reçu : ${state.relais ? 'allumée' : 'éteinte'}` : 'Aucun état reçu');
    card.querySelector('[data-power-detail]').textContent = detail;
    badge(card.querySelector('[data-programme]'), state.programme ? 'activé' : 'désactivé', state.programme);
    const temperatureConnue = state.temperature !== null;
    card.querySelector('[data-temperature]').textContent = temperatureConnue ? `${state.temperature.toLocaleString('fr-FR')} °C` : 'Indisponible';
    card.querySelector('[data-temperature-detail]').textContent = temperatureConnue
      ? (state.en_ligne ? '' : 'Dernière mesure reçue · prise hors ligne')
      : (state.en_ligne ? 'Aucune mesure du capteur' : 'En attente d’une mesure');
    card.querySelector('[data-alert]').hidden = !state.alerte_temperature;
    for (const button of card.querySelectorAll('[data-sortie] button')) button.disabled = !state.en_ligne;
  }

  async function refresh() {
    try {
      const response = await fetch(url, { headers: { Accept: 'application/json' }, cache: 'no-store' });
      if (!response.ok || response.redirected) throw new Error('Session ou connexion interrompue.');
      const { prises, detectees } = await response.json();
      const nouvelles = detectees.map(d => d.mac).sort().join(',');
      const ids = prises.map(p => p.id).sort().join(',');
      const cartes = [...document.querySelectorAll('[data-prise-id]')].map(c => c.dataset.priseId).sort().join(',');
      if ((nouvelles && nouvelles !== connues) || ids !== cartes) {
        // Prise détectée, ajoutée ou retirée ailleurs (téléphone) : on recharge la page.
        if (!document.activeElement || !document.activeElement.closest('form')) location.reload();
      }
      for (const state of prises) {
        const card = document.querySelector(`[data-prise-id="${state.id}"]`);
        if (card) update(card, state);
      }
      const global = document.getElementById('etat-global');
      const etatGlobal = !prises.length || prises.some(state => !state.en_ligne) ? 'inconnu'
        : prises.every(state => state.relais) ? 'toutes ON'
        : prises.some(state => state.relais) ? 'mixtes' : 'toutes OFF';
      badge(global, etatGlobal, etatGlobal === 'toutes ON');
      error.hidden = true;
    } catch (failure) {
      error.hidden = false;
    } finally {
      setTimeout(refresh, 2000);
    }
  }
  refresh();
})();
