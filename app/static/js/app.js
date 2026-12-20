document.addEventListener("DOMContentLoaded", function () {
  if (!window.bootstrap) {
    return;
  }

  document.querySelectorAll(".toast").forEach(function (toastElement) {
    new window.bootstrap.Toast(toastElement).show();
  });
});

// Forms with data-confirm ask before they are submitted (used for destructive actions).
document.addEventListener("submit", (event) => {
  const message = event.target.dataset && event.target.dataset.confirm;
  if (message && !window.confirm(message)) {
    event.preventDefault();
  }
});
