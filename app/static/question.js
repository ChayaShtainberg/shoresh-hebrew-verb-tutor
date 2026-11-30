/* The question screen: the root field, the red frames of the fields to fix, the messages, and the place of the
   question on the screen.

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
   A field is "entered" when it is pressed (mouse or finger) or reached with the keyboard (focus). The drop-down
   lists of the site's design (appearance: base-select) give the focus back to the list right after a choice; that
   focus is not an entering, or it would hide the message that the choice has just shown.
   - server:      a message from the server (only when the answer was sent without this script).
                  Disappears at the next key or click.

   The red frames stay until the field is fixed: the root at 3 letters, an empty list once chosen,
   and the tense and the person together, once they go together. For נוכחים or נוכחות in the future or the
   imperative only the person is marked ("personOnly"): the tense is right, and the person should be נוכחים/ות.
   The form is not sent until every field is complete and the tense has the person.

   The style sheet puts the question a little above the middle of the screen. Once the page is ready, this script
   keeps it there ("pinned"), so that the messages grow downwards and the question does not move.

   A question already answered comes locked from the server, without this script.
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

  // Whether the wrong pair is one where only the person is wrong (נוכחים in the future: נוכחים/ות).
  function personOnly() {
    const persons = data.personOnly[tense.value];
    return Boolean(persons && persons.includes(person.value));
  }

  // The fields that a wrong pair marks: the tense and the person, or the person alone.
  function pairFields() {
    if (combinationMessage() === null) {
      return [];
    }
    return personOnly() ? [person] : [tense, person];
  }

  // Give every field the red frame it needs now, and take it away from the fields that were fixed.
  function updateFrames() {
    fields.forEach(function (field) {
      if (marked.has(field) && isComplete(field)) {
        marked.delete(field);
      }
    });
    const pair = pairFields();
    fields.forEach(function (field) {
      field.classList.toggle("err", marked.has(field) || pair.includes(field));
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

  // The list that was just chosen in, until its focus comes back (base-select), or until the next key or press.
  let chosen = null;

  function enter(field) {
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
  }

  fields.forEach(function (field) {
    // A list opened with the mouse gets no focus until the choice is made, so pressing it is the entering.
    field.addEventListener("pointerdown", function () {
      enter(field);
    });
    field.addEventListener("focus", function () {
      if (field === chosen) {
        chosen = null;           // the focus that a list gets back after a choice
        return;
      }
      enter(field);
    });
  });

  ["keydown", "pointerdown"].forEach(function (name) {
    document.addEventListener(name, function () {
      chosen = null;
    }, true);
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
      chosen = select;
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

  // ---- The place of the question ----

  const sheet = document.querySelector(".question-sheet");
  const column = sheet.querySelector(".column");

  // Keep the question where the style sheet put it: its distance from the top of the sheet becomes the sheet's
  // padding, and the sheet stops centering it. Measured again when the window changes size.
  function pin() {
    sheet.classList.remove("pinned");
    sheet.style.paddingTop = "";
    const top = column.getBoundingClientRect().top - sheet.getBoundingClientRect().top;
    sheet.style.paddingTop = top + "px";
    sheet.classList.add("pinned");
  }

  if (document.fonts && document.fonts.ready) {
    document.fonts.ready.then(pin);
  } else {
    pin();
  }
  window.addEventListener("resize", pin);

  updateFrames();
}());
