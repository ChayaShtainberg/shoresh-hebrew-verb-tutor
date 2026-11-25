/* The question screen: the root field, the red frames of the fields to fix, and the messages.

   The root field takes only the 22 regular letters, up to 4 of them, and shows them with dashes
   between them (ש, ש-מ, ש-מ-ר). Letters are always added at the end, and Backspace removes the last one.

   Each message has its own small box under the fields, and they are shown in this order. None of them
   disappears by itself after some time:
   - letters:     a character that is not a regular letter was typed in the root. It is not taken.
                  The message disappears at the next key or click.
   - short:       the root was left (for any other place, "הגשה" too) with one or two letters.
                  Disappears when the root is entered again.
   - combination: the tense has no such person. Shown as soon as they are chosen, and at "הגשה".
                  Disappears when the tense or the person is entered.
   - missing:     "הגשה" with an empty field, or a root of one or two letters.
                  Disappears when one of the fields marked as not complete is entered.
   - server:      a message from the server (only when the answer was sent without this script).
                  Disappears at the next key or click.

   The red frames stay until the field is fixed: the root at 3 letters, an empty list once chosen,
   and the tense and the person together, once they go together.
   The form is not sent until every field is complete and the tense has the person.

   Back on a question already answered (with the browser's "back"), the fields show the answer, locked, and
   instead of "הגשה" there is the way to the card. The answer is kept in the browser's sessionStorage when it
   is sent, under the form's id (a form is never asked twice in a session).

   The letters and the messages come from the server (shoresh.answers), in the page's "question-data". */

"use strict";

(function () {
  const data = JSON.parse(document.getElementById("question-data").textContent);
  const form = document.querySelector("form.answer");
  const root = document.getElementById("root");
  const binyan = document.getElementById("binyan");
  const tense = document.getElementById("tense");
  const person = document.getElementById("person");
  const fields = [root, binyan, tense, person];

  // The fewest letters of a complete root, and the most.
  const SHORTEST = 3;
  const LONGEST = 4;

  // The fields with a red frame because they are not complete (at "הגשה", or the root when it was left
  // with one or two letters), until each of them is complete. The frames of a wrong pair are not here.
  const marked = new Set();

  // The box of one kind of message.
  function box(kind) {
    return document.querySelector('.msg[data-kind="' + kind + '"]');
  }

  function show(kind, text) {
    const message = box(kind);
    message.querySelector(".msg-text").textContent = text;
    message.hidden = false;
  }

  function hide(kind) {
    const message = box(kind);
    if (message) {
      message.hidden = true;
    }
  }

  // ---- What is wrong now ----

  // The letters of the root, without the dashes.
  function rootLetters() {
    return Array.from(root.value.split("-").join(""));
  }

  function isComplete(field) {
    return field === root ? rootLetters().length >= SHORTEST : field.value !== "";
  }

  // The message of the chosen tense and person, or null when they go together or one is not chosen.
  function combinationMessage() {
    const messages = data.combinations[tense.value];
    return messages && messages[person.value] ? messages[person.value] : null;
  }

  // Give every field the red frame it needs now, and take it away from the fields that were fixed.
  function updateFrames() {
    fields.forEach(function (field) {
      if (marked.has(field) && isComplete(field)) {
        marked.delete(field);
      }
    });
    const wrongPair = combinationMessage() !== null;
    fields.forEach(function (field) {
      const wrong = marked.has(field) || (wrongPair && (field === tense || field === person));
      field.classList.toggle("err", wrong);
    });
  }

  // ---- The root field ----

  function caretToEnd() {
    const end = root.value.length;
    root.setSelectionRange(end, end);
  }

  // Put the letters in the field, at most 4, with dashes between them, and the caret at the end.
  function setLetters(letters) {
    root.value = letters.slice(0, LONGEST).join("-");
    caretToEnd();
    updateFrames();
  }

  // The letters of the text, and a message if it had anything else.
  function lettersOf(text) {
    const chars = Array.from(text);
    const letters = chars.filter(function (char) { return data.letters.includes(char); });
    if (letters.length < chars.length) {
      show("letters", data.messages.letters);
    }
    return letters;
  }

  // Typing, pasting and deleting are done here, so that they always happen at the end:
  // a letter is added after the last one, and Backspace removes the last letter with its dash.
  // When a part of the field is selected, typing or deleting replaces it all.
  root.addEventListener("beforeinput", function (event) {
    const type = event.inputType;
    const selected = root.selectionStart !== root.selectionEnd;
    if (type === "insertText" || type === "insertReplacementText" || type === "insertFromPaste" || type === "insertFromDrop") {
      event.preventDefault();
      const text = event.data !== null ? event.data : (event.dataTransfer ? event.dataTransfer.getData("text/plain") : "");
      const kept = selected ? [] : rootLetters();
      setLetters(kept.concat(lettersOf(text)));
    } else if (type.startsWith("delete")) {
      event.preventDefault();
      setLetters(selected ? [] : rootLetters().slice(0, -1));
    }
  });

  // Anything that reached the field another way (like a phone keyboard's suggestions) is shaped the same way.
  function shapeRoot() {
    setLetters(lettersOf(root.value.split("-").join("")));
  }

  root.addEventListener("input", function (event) {
    if (!event.isComposing) {
      shapeRoot();
    }
  });
  root.addEventListener("compositionend", shapeRoot);

  // The arrows and Home/End would move the caret away from the end, so they do nothing here.
  root.addEventListener("keydown", function (event) {
    if (["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "End"].includes(event.key)) {
      event.preventDefault();
    }
  });

  // Whether the mouse (or a finger) is pressing "הגשה" right now. The root is left as soon as the button is
  // pressed, before the click. A message shown at that moment would push the button down, and the click
  // would miss it. So in that case the message is shown by "הגשה" itself, after the click.
  let pressingSubmit = false;
  document.addEventListener("pointerdown", function (event) {
    pressingSubmit = event.target.closest('button[type="submit"]') !== null;
  }, true);

  // Leaving the root with one or two letters: the message about the root.
  root.addEventListener("blur", function () {
    const count = rootLetters().length;
    if (count > 0 && count < SHORTEST && !pressingSubmit) {
      marked.add(root);
      updateFrames();
      show("short", data.messages.short);
    }
  });

  // ---- Entering a field: the messages about it disappear ----

  fields.forEach(function (field) {
    field.addEventListener("focus", function () {
      if (field === root) {
        hide("short");
        setTimeout(caretToEnd, 0);
      }
      if (field === tense || field === person) {
        hide("combination");
      }
      if (marked.has(field)) {
        hide("missing");
      }
    });
  });

  // Any key or click: the message about the letters, and the server's message, disappear.
  // A wrong character typed again shows the message again right away (see lettersOf).
  // "click" and not "mousedown": a message that disappears while a button is pressed would move the button
  // away from under the mouse.
  ["keydown", "click"].forEach(function (name) {
    document.addEventListener(name, function () {
      hide("letters");
      hide("server");
    }, true);
  });

  // ---- The drop-down lists ----

  [binyan, tense, person].forEach(function (select) {
    function changed() {
      select.classList.toggle("empty", select.value === "");
      updateFrames();
    }
    select.addEventListener("change", changed);
    select.classList.toggle("empty", select.value === "");
  });

  // A tense and a person that do not go together: the message, as soon as they are chosen.
  [tense, person].forEach(function (select) {
    select.addEventListener("change", function () {
      const message = combinationMessage();
      if (message) {
        show("combination", message);
      } else {
        hide("combination");
      }
    });
  });

  // ---- "הגשה" ----

  form.addEventListener("submit", function (event) {
    const count = rootLetters().length;
    const message = combinationMessage();
    fields.forEach(function (field) {
      if (!isComplete(field)) {
        marked.add(field);
      }
    });
    if (marked.size === 0 && !message) {
      remember();
      return;
    }
    event.preventDefault();
    if (count > 0 && count < SHORTEST) {
      show("short", data.messages.short);
    }
    if (message) {
      show("combination", message);
    }
    if (marked.size > 0) {
      show("missing", data.messages.missing);
    }
    updateFrames();
  });

  // ---- A question already answered ----

  const KEY = "answered-" + form.dataset.form;

  // Keep the answer that is being sent. Some browsers do not allow sessionStorage; then nothing is kept.
  function remember() {
    try {
      sessionStorage.setItem(KEY, JSON.stringify({
        root: root.value, binyan: binyan.value, tense: tense.value, person: person.value,
      }));
    } catch (error) {
      // Without sessionStorage the page is not locked, and the server still takes no second answer.
    }
  }

  function answered() {
    try {
      return JSON.parse(sessionStorage.getItem(KEY));
    } catch (error) {
      return null;
    }
  }

  function forget() {
    try {
      sessionStorage.removeItem(KEY);
    } catch (error) {
      // Nothing to forget.
    }
  }

  // Show the answer that was sent, in fields that cannot be changed, and the way to the card.
  function lock(values) {
    root.value = values.root;
    binyan.value = values.binyan;
    tense.value = values.tense;
    person.value = values.person;
    marked.clear();
    fields.forEach(function (field) {
      field.disabled = true;
      field.classList.remove("err", "empty");
    });
    document.querySelectorAll(".msg").forEach(function (message) { message.hidden = true; });
    form.classList.add("locked");
    form.querySelector(".actions").hidden = true;
    form.querySelector(".locked-row").hidden = false;
  }

  // Whether the page came back with "back" or "forward", from the browser's memory or its cache.
  function fromHistory(event) {
    if (event.persisted) {
      return true;
    }
    const entries = performance.getEntriesByType ? performance.getEntriesByType("navigation") : [];
    return entries.length > 0 && entries[0].type === "back_forward";
  }

  window.addEventListener("pageshow", function (event) {
    const values = answered();
    if (values && fromHistory(event)) {
      lock(values);
    } else if (values) {
      forget();   // the page came from the server, so its question was not answered yet
    }
  });

  updateFrames();
}());
