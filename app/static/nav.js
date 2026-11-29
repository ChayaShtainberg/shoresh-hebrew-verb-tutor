/* The lists that open from a button ("שאלות קודמות", "מעבר לשאלה"): a click outside the list, a click on one of
   its rows, or Escape closes it.

   The lists are <details>, which open and close by themselves without this script; without it, an open list stays
   open until its button is clicked again. */

"use strict";

(function () {
  const lists = Array.from(document.querySelectorAll("details.prev"));

  function closeAll(except) {
    lists.forEach(function (list) {
      if (list !== except) {
        list.open = false;
      }
    });
  }

  // A click outside a list closes it; a click on a row closes its list too (the page may stay, as with "#card-3").
  document.addEventListener("click", function (event) {
    const inside = event.target.closest("details.prev");
    if (inside && event.target.closest("a")) {
      inside.open = false;
      return;
    }
    closeAll(inside);
  });

  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") {
      closeAll(null);
    }
  });
}());
