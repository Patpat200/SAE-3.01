(() => {
  const url = document.currentScript.dataset.url;
  const error = document.getElementById('erreur-etats');

  function update(card, state) {
    card.querySelector('[data-nom]').textContent = state.nom;
    card.querySelector('[data-mqtt-id]').textContent = state.identifiant_mqtt ?? 'Identifiant MQTT à configurer';
    const status = card.querySelector('[data-status]');
    status.className = `prise-status ${state.en_ligne ? (state.relais ? 'is-on' : 'is-off') : 'is-unknown'}`;
    card.querySelector('[data-connection]').textContent = state.en_ligne ? 'En ligne' : 'Hors ligne';
    card.querySelector('[data-power]').textContent = state.en_ligne ? (state.relais ? 'ALLUMÉE' : 'ÉTEINTE') : 'ÉTAT INCONNU';
    const detail = state.en_ligne
      ? (state.relais ? 'Relais fermé · sortie alimentée' : 'Relais ouvert · sortie coupée')
      : (state.derniere_vue ? `Dernier état reçu : ${state.relais ? 'allumée' : 'éteinte'}` : 'Aucun état reçu');
    card.querySelector('[data-power-detail]').textContent = detail;
    card.querySelector('[data-led]').textContent = `LED : ${state.en_ligne ? (state.led ? 'allumée' : 'éteinte') : 'inconnue'}`;
    card.querySelector('[data-temperature]').textContent = state.temperature === null ? 'inconnue' : `${state.temperature.toLocaleString('fr-FR')} °C`;
    card.querySelector('[data-alert]').hidden = !state.alerte_temperature;
    for (const button of card.querySelectorAll('[data-sortie] button')) button.disabled = !state.en_ligne;
  }

  async function refresh() {
    try {
      const response = await fetch(url, { headers: { Accept: 'application/json' }, cache: 'no-store' });
      if (!response.ok || response.redirected) throw new Error('Session ou connexion interrompue.');
      const { prises } = await response.json();
      for (const state of prises) {
        const card = document.querySelector(`[data-prise-id="${state.id}"]`);
        if (card) update(card, state);
      }
      const global = document.getElementById('led-global');
      global.textContent = !prises.length || prises.some(state => !state.en_ligne) ? 'inconnu'
        : prises.every(state => state.led) ? 'toutes ON'
        : prises.some(state => state.led) ? 'mixtes' : 'toutes OFF';
      error.hidden = true;
    } catch (failure) {
      error.hidden = false;
    } finally {
      setTimeout(refresh, 2000);
    }
  }
  refresh();
})();
