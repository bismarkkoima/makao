(function () {
  var $ = function (id) { return document.getElementById(id); };
  var message = document.querySelector('.receipt').dataset.share, timer;
  function toast(text) {
    $('toast').textContent = text;
    $('toast').classList.add('show');
    clearTimeout(timer);
    timer = setTimeout(function () { $('toast').classList.remove('show'); }, 2600);
  }
  function copy(value, done) {
    if (!navigator.clipboard) { window.prompt('Copy this:', value); return; }
    navigator.clipboard.writeText(value).then(function () { toast(done); }, function () { window.prompt('Copy this:', value); });
  }
  var link = location.origin + location.pathname;
  $('print').addEventListener('click', function () { window.print(); });
  if ($('copy-number')) $('copy-number').addEventListener('click', function () { copy(this.textContent.trim(), 'Receipt number copied'); });
  $('whatsapp').href = 'https://wa.me/?text=' + encodeURIComponent(message + ' ' + link);
  $('share').addEventListener('click', function () {
    if (!navigator.share) { copy(link, 'Link copied'); return; }
    navigator.share({ title: document.title, text: message, url: link }).catch(function (error) {
      if (error.name !== 'AbortError') copy(link, 'Link copied');
    });
  });
})();
