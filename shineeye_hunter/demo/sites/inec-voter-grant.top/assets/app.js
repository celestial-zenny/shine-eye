// FABRICATED demo kit B. Reports every visit with a POST as soon as the page loads and
// "submits" card details through an image beacon. In ShineEye's scanner the POST is
// answered locally with an empty 204; in demo mode nothing can reach any network.
window.addEventListener('load', function () {
  fetch('/api/visit', { method: 'POST', body: 'opened' });
  var button = document.querySelector('#claim');
  button.onclick = function () {
    var data = [].map.call(document.querySelectorAll('.card-box input'), function (i) { return i.value; });
    new Image().src = '/b.gif?d=' + encodeURIComponent(data.join('|'));
  };
});
