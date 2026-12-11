// FABRICATED demo kit A form handler. A real kit would post the victim's details to the
// operator; here it only runs inside ShineEye's scanner, which answers the POST with an
// empty 204 and never lets it out (and in demo mode there is no network at all).
document.addEventListener('DOMContentLoaded', function () {
  var form = document.getElementById('verify-form');
  if (!form) { return; }
  form.addEventListener('submit', function (event) {
    event.preventDefault();
    fetch('/api/v1/collect', { method: 'POST', body: new FormData(form) });
    document.getElementById('status').textContent = 'Verification in progress...';
  });
});
