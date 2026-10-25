// Kit A's form handler. In a real kit this would post the victim's details to
// the operator; here it only runs inside the scanner, which answers the POST
// with an empty 204.
document.addEventListener('DOMContentLoaded', function () {
  var form = document.getElementById('verify-form');
  if (!form) { return; }
  form.addEventListener('submit', function (event) {
    event.preventDefault();
    fetch('/api/v1/collect', { method: 'POST', body: new FormData(form) });
    document.getElementById('status').textContent = 'Verification in progress...';
  });
});
