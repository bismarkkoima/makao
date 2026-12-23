(function () {
  var $ = function (q, from) { return (from || document).querySelector(q); };
  var $$ = function (q, from) { return Array.from((from || document).querySelectorAll(q)); };

  // Stop a slow connection from turning one tap into two submissions.
  document.addEventListener('submit', function (event) {
    var form = event.target;
    if (form.method !== 'post') return;
    if (form.dataset.sent) { event.preventDefault(); return; }
    form.dataset.sent = '1';
    var button = $('button', form);
    if (button) button.textContent = 'Working…';
  });
  window.addEventListener('pageshow', function (event) { if (event.persisted) location.reload(); });

  // The lights come on once per visit.
  if ($('.sky .street') && document.visibilityState === 'visible' && !sessionStorage.getItem('lit')) {
    sessionStorage.setItem('lit', '1');
    document.body.classList.add('arrive');
  }

  // Who lives behind a window.
  var tip = $('#tip');
  function showTip(event) {
    var link = event.target.closest && event.target.closest('[data-tip]');
    if (!tip || !link) { if (tip) tip.hidden = true; return; }
    $('b', tip).textContent = link.dataset.tip;
    $('span', tip).textContent = link.dataset.tip2;
    tip.hidden = false;
    var box = link.getBoundingClientRect();
    tip.style.left = Math.max(8, Math.min(innerWidth - tip.offsetWidth - 8, box.left + box.width / 2 - tip.offsetWidth / 2)) + 'px';
    tip.style.top = Math.max(8, box.top - tip.offsetHeight - 10) + 'px';
  }
  document.addEventListener('pointerover', function (event) { if (event.pointerType === 'mouse') showTip(event); });
  document.addEventListener('focusin', showTip);
  document.addEventListener('scroll', function () { if (tip) tip.hidden = true; }, true);

  // Tenant details slide over the page. Anything unexpected falls back to opening the full page.
  var panel = $('#panel');
  document.addEventListener('click', function (event) {
    var link = event.target.closest('a[data-panel]');
    if (!link || !panel || event.ctrlKey || event.metaKey || event.shiftKey || event.button) return;
    event.preventDefault();
    fetch(link.href).then(function (reply) {
      if (!reply.ok || reply.redirected) throw 0;
      return reply.text();
    }).then(function (text) {
      var page = new DOMParser().parseFromString(text, 'text/html'), body = $('#panel-body');
      var sky = document.createElement('div');
      sky.className = 'sky tenant';
      sky.append($('.hero', page));
      body.replaceChildren(sky, $('main', page));
      $('main', body).removeAttribute('id');
      $('.full', panel).href = link.href;
      if (tip) tip.hidden = true;
      panel.showModal();
      panel.scrollTop = 0;
    }).catch(function () { location.href = link.href; });
  });
  if (panel) {
    $('.close', panel).addEventListener('click', function () { panel.close(); });
    panel.addEventListener('click', function (event) { if (event.target === panel) panel.close(); });
  }

  // Quick search.
  var palette = $('#palette'), ask = $('#ask'), found = $('#found'), wait, turn = 0;
  function look() {
    var mine = ++turn;
    fetch('/find?q=' + encodeURIComponent(ask.value)).then(function (r) { return r.ok && !r.redirected ? r.text() : ''; }).then(function (text) {
      if (mine !== turn) return;
      found.innerHTML = text;
      var first = $('a', found);
      if (first && ask.value) first.classList.add('on');
    });
  }
  function openSearch() { if (palette && !palette.open) { palette.showModal(); ask.select(); look(); } }
  if (palette) {
    $('#find').addEventListener('click', openSearch);
    document.addEventListener('keydown', function (event) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') { event.preventDefault(); openSearch(); }
    });
    ask.addEventListener('input', function () { clearTimeout(wait); wait = setTimeout(look, 140); });
    ask.addEventListener('keydown', function (event) {
      var links = $$('a', found), at = links.findIndex(function (a) { return a.classList.contains('on'); });
      if (event.key === 'Enter') { event.preventDefault(); if (links[at]) location.href = links[at].href; }
      if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp' || !links.length) return;
      event.preventDefault();
      if (links[at]) links[at].classList.remove('on');
      at = (at + (event.key === 'ArrowDown' ? 1 : -1) + links.length) % links.length;
      links[at].classList.add('on');
      links[at].scrollIntoView({ block: 'nearest' });
    });
    palette.addEventListener('click', function (event) { if (event.target === palette) palette.close(); });
  }

  // Ledger filters and sorting.
  var ledger = $('#ledger');
  if (ledger) {
    var rows = $$('tbody tr', ledger), show = '', place = $('#place'), who = $('#who');
    var filter = function () {
      var left = 0, words = who.value.trim().toLowerCase();
      rows.forEach(function (row) {
        row.hidden = !!(show && row.dataset.status !== show || place && place.value && row.dataset.place !== place.value || words && row.dataset.name.indexOf(words) < 0);
        left += !row.hidden;
      });
      $('.empty', ledger).hidden = left > 0;
    };
    $$('[data-show]', ledger).forEach(function (button) {
      button.addEventListener('click', function () {
        show = button.dataset.show;
        $$('[data-show]', ledger).forEach(function (b) { b.setAttribute('aria-pressed', b === button); });
        filter();
      });
    });
    who.addEventListener('input', filter);
    if (place) place.addEventListener('change', filter);
    $$('[data-sort]', ledger).forEach(function (button) {
      button.addEventListener('click', function () {
        var head = button.closest('th'), key = button.dataset.sort, up = head.getAttribute('aria-sort') !== 'ascending';
        $$('[aria-sort]', ledger).forEach(function (th) { th.setAttribute('aria-sort', 'none'); });
        head.setAttribute('aria-sort', up ? 'ascending' : 'descending');
        rows.sort(function (a, b) {
          var order = key === 'balance' ? a.dataset.balance - b.dataset.balance : a.dataset.name.localeCompare(b.dataset.name);
          return up ? order : -order;
        });
        $('tbody', ledger).append.apply($('tbody', ledger), rows);
      });
    });
  }

  // Read any day off the chart.
  var chart = $('.chart');
  if (chart) {
    var now = JSON.parse(chart.dataset.now), then = JSON.parse(chart.dataset.then), svg = $('svg', chart), rest = $('[data-when]', chart).textContent;
    var cash = function (cents) { return 'KES ' + (cents / 100).toLocaleString('en-US', { maximumFractionDigits: 2 }); };
    var read = function (day) {
      var x = 44 + (day - 1) * 310 / 30, mine = Math.min(day, now.length);
      $('.cross', chart).setAttribute('d', 'M' + x + ' 14V150');
      $('[data-v1]', chart).textContent = day > now.length ? 'Not yet' : cash(now[mine - 1]);
      $('[data-v2]', chart).textContent = cash(then[day - 1]);
      $('[data-when]', chart).textContent = 'Up to day ' + day;
    };
    svg.addEventListener('pointermove', function (event) {
      var box = svg.getBoundingClientRect();
      chart.classList.add('live');
      read(Math.max(1, Math.min(31, Math.round(((event.clientX - box.left) / box.width * 360 - 44) / (310 / 30)) + 1)));
    });
    svg.addEventListener('pointerleave', function () { chart.classList.remove('live'); read(now.length); $('[data-when]', chart).textContent = rest; });
  }

  // Months light up as the amount is typed.
  var live = $('[data-preview]'), amount = $('[name=amount]');
  if (live && amount) {
    var pause, latest = 0;
    amount.addEventListener('input', function () {
      clearTimeout(pause);
      pause = setTimeout(function () {
        var mine = ++latest;
        fetch(live.dataset.preview + '?amount=' + encodeURIComponent(amount.value)).then(function (r) { return r.ok && !r.redirected ? r.text() : ''; })
          .then(function (text) { if (text && mine === latest) live.innerHTML = text; });
      }, 160);
    });
  }

  // The reminder as a tenant would see it, while it is being written.
  var sample = $('[data-sample]'), words = $('[name=reminder]');
  if (sample && words) {
    var fixed = JSON.parse(sample.dataset.sample), write = function () {
      var value = function (n) { return $('[name=' + n + ']').value.trim(); }, how = value('pay_how').replace(/\.$/, '');
      var fill = Object.assign({}, fixed, { business: value('business'), contact: value('contact'), pay: how ? how + '.' : '' });
      var text = words.value.replace(/\{(\w+)\}/g, function (all, key) { return key in fill ? fill[key] : all; }).split(/\s+/).join(' ').trim();
      var plain = /^[\x00-\x7f]*$/.test(text), one = plain ? 160 : 70, more = plain ? 153 : 67;
      $('p', sample).textContent = text;
      $('small', sample).textContent = (text.length <= one ? 1 : Math.ceil(text.length / more)) + ' SMS';
    };
    words.form.addEventListener('input', write);
  }

  // Texts sent from this phone: iPhones expect a different link, and Makao notes that the message was opened.
  $$('a[data-log]').forEach(function (link) {
    if (/iPhone|iPad|iPod/.test(navigator.userAgent)) link.href = link.href.replace('?body=', '&body=');
    link.addEventListener('click', function () {
      fetch(link.dataset.log, { method: 'POST', keepalive: true, headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
        body: 'csrf=' + encodeURIComponent(link.dataset.csrf) + '&kind=' + link.dataset.kind });
      link.textContent = 'Open again';
      link.classList.add('plain');
    });
  });
})();
