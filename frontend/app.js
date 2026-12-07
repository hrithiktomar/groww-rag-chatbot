/* Groww Fund Facts — stateless facts-only chat client. */
(function () {
  "use strict";

  const FALLBACK_META = {
    amc: "HDFC Mutual Fund",
    schemes: [
      "HDFC Large Cap Fund Direct Growth",
      "HDFC Flexi Cap Direct Plan Growth",
      "HDFC ELSS Tax Saver Fund Direct Plan Growth",
      "HDFC Mid Cap Fund Direct Growth",
    ],
    examples: [
      "What is the expense ratio of HDFC Large Cap Fund Direct Growth?",
      "What is the exit load for HDFC Mid Cap Fund Direct Growth?",
      "What is the lock-in period for HDFC ELSS Tax Saver Fund Direct Plan Growth?",
    ],
    disclaimer: "Facts-only. No investment advice.",
    last_updated: "",
    max_message_length: 500,
  };

  const STATUS_LABELS = {
    refusal: "Facts only",
    privacy_warning: "Privacy",
    not_found: "Not found",
    out_of_scope: "Out of scope",
    clarification: "Clarification",
    error: "Error",
  };

  const state = {
    meta: FALLBACK_META,
    busy: false,
    hasMessages: false,
  };

  const els = {};

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }

  function init() {
    els.chat = document.getElementById("chat");
    els.welcome = document.getElementById("welcome");
    els.examples = document.getElementById("examples");
    els.messages = document.getElementById("messages");
    els.form = document.getElementById("composer");
    els.input = document.getElementById("message-input");
    els.send = document.getElementById("send-button");
    els.disclaimer = document.getElementById("disclaimer");
    els.limit = document.getElementById("limit");

    if (!els.chat || !els.form || !els.input || !els.send) {
      return;
    }

    bindEvents();
    applyMeta(FALLBACK_META);
    loadMeta();

    if (window.matchMedia("(min-width: 720px)").matches) {
      els.input.focus();
    }
  }

  function bindEvents() {
    els.form.addEventListener("submit", function (event) {
      event.preventDefault();
      sendQuestion(els.input.value);
    });

    els.input.addEventListener("input", function () {
      clearInvalid();
      autoResize();
      updateLimit();
    });

    els.input.addEventListener("keydown", function (event) {
      if (
        event.key === "Enter" &&
        !event.shiftKey &&
        !event.isComposing &&
        event.keyCode !== 229
      ) {
        event.preventDefault();
        sendQuestion(els.input.value);
      }
    });
  }

  function loadMeta() {
    fetch("/api/meta", { headers: { Accept: "application/json" } })
      .then(function (response) {
        if (!response.ok) {
          throw new Error("meta unavailable");
        }
        return response.json();
      })
      .then(function (meta) {
        if (meta && typeof meta === "object") {
          applyMeta(meta);
        }
      })
      .catch(function () {
        /* Keep the static fallback; the chat endpoint may still work. */
      });
  }

  function applyMeta(meta) {
    const maxLength = Number(meta.max_message_length);
    state.meta = {
      amc: meta.amc || FALLBACK_META.amc,
      schemes: Array.isArray(meta.schemes) ? meta.schemes : FALLBACK_META.schemes,
      examples: Array.isArray(meta.examples)
        ? meta.examples
        : FALLBACK_META.examples,
      disclaimer: meta.disclaimer || FALLBACK_META.disclaimer,
      last_updated: meta.last_updated || "",
      max_message_length:
        Number.isFinite(maxLength) && maxLength > 0
          ? maxLength
          : FALLBACK_META.max_message_length,
    };

    els.input.maxLength = state.meta.max_message_length;
    if (els.disclaimer) {
      els.disclaimer.textContent = state.meta.disclaimer;
    }
    renderExamples(state.meta.examples);
  }

  function renderExamples(examples) {
    if (!els.examples) {
      return;
    }
    els.examples.textContent = "";
    const unique = [];
    examples.forEach(function (example) {
      const text = String(example || "").trim();
      if (text && unique.indexOf(text) === -1) {
        unique.push(text);
      }
    });

    unique.slice(0, 3).forEach(function (text) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "example";
      button.textContent = text;
      button.addEventListener("click", function () {
        sendQuestion(text);
      });
      els.examples.appendChild(button);
    });
  }

  function sendQuestion(raw, options) {
    const opts = options || {};
    if (state.busy) {
      return;
    }

    const question = String(raw || "").trim();
    if (!question) {
      markInvalid("Type a question first.");
      els.input.focus();
      return;
    }

    const maxLength = state.meta.max_message_length;
    if (question.length > maxLength) {
      markInvalid("Please keep it under " + maxLength + " characters.");
      els.input.focus();
      return;
    }

    clearInvalid();

    if (opts.echo !== false) {
      appendUserMessage(question);
    }
    if (opts.removeNode && opts.removeNode.parentNode) {
      opts.removeNode.remove();
    }

    hideWelcome();
    els.input.value = "";
    autoResize();
    updateLimit();

    state.busy = true;
    setBusy(true);
    const loading = appendLoading();
    scrollToBottom();

    fetch("/api/chat", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify({ message: question }),
    })
      .then(function (response) {
        return response
          .json()
          .catch(function () {
            return null;
          })
          .then(function (data) {
            if (!response.ok) {
              const apiMessage =
                data && data.error && data.error.message
                  ? data.error.message
                  : "The request failed (" + response.status + ").";
              throw new Error(apiMessage);
            }
            if (!data || typeof data.answer !== "string") {
              throw new Error("The assistant returned an unexpected response.");
            }
            return data;
          });
      })
      .then(function (data) {
        loading.remove();
        appendAssistantMessage(data);
      })
      .catch(function (error) {
        loading.remove();
        appendErrorMessage(
          error && error.message
            ? error.message
            : "Couldn't reach the assistant. Check your connection and try again.",
          question
        );
        els.input.value = question;
        autoResize();
        updateLimit();
        els.input.focus();
      })
      .then(function () {
        state.busy = false;
        setBusy(false);
        scrollToBottom();
      });
  }

  function setBusy(busy) {
    els.send.disabled = busy;
    els.form.setAttribute("aria-busy", busy ? "true" : "false");
  }

  function hideWelcome() {
    if (els.welcome) {
      els.welcome.classList.add("is-hidden");
    }
    state.hasMessages = true;
  }

  function appendUserMessage(text) {
    const node = document.createElement("div");
    node.className = "message message--user";

    const bubble = document.createElement("div");
    bubble.className = "bubble";
    bubble.textContent = text;

    node.appendChild(bubble);
    els.messages.appendChild(node);
    scrollToBottom();
  }

  function appendAssistantMessage(data) {
    const type = typeof data.type === "string" ? data.type : "factual";
    const node = document.createElement("div");
    node.className = "message message--assistant";
    node.dataset.type = type;

    const avatar = document.createElement("div");
    avatar.className = "avatar";
    avatar.setAttribute("aria-hidden", "true");
    avatar.textContent = "G";

    const bubble = document.createElement("div");
    bubble.className = "bubble";

    if (STATUS_LABELS[type]) {
      const status = document.createElement("p");
      status.className = "status";
      status.textContent = STATUS_LABELS[type];
      bubble.appendChild(status);
    }

    const parsed = splitAnswer(data.answer);
    const body = document.createElement("p");
    body.className = "answer-text";
    body.textContent = parsed.body || "No answer text was returned.";
    bubble.appendChild(body);

    const citation = safeCitation(data.citation);
    if (citation) {
      const link = document.createElement("a");
      link.className = "citation";
      link.href = citation.url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.textContent = citation.title;
      bubble.appendChild(link);
    }

    const date =
      typeof data.last_updated === "string" && data.last_updated
        ? data.last_updated
        : parsed.freshness;
    if (date) {
      const freshness = document.createElement("p");
      freshness.className = "freshness";
      freshness.textContent = "Last updated from sources: " + date;
      bubble.appendChild(freshness);
    }

    node.appendChild(avatar);
    node.appendChild(bubble);
    els.messages.appendChild(node);
  }

  function appendLoading() {
    const node = document.createElement("div");
    node.className = "message message--assistant message--loading";
    node.setAttribute("role", "status");

    const avatar = document.createElement("div");
    avatar.className = "avatar";
    avatar.setAttribute("aria-hidden", "true");
    avatar.textContent = "G";

    const bubble = document.createElement("div");
    bubble.className = "bubble";

    const dots = document.createElement("span");
    dots.className = "dots";
    dots.setAttribute("aria-hidden", "true");
    for (let i = 0; i < 3; i += 1) {
      dots.appendChild(document.createElement("span"));
    }

    const label = document.createElement("span");
    label.textContent = "Searching approved pages…";

    bubble.appendChild(dots);
    bubble.appendChild(label);
    node.appendChild(avatar);
    node.appendChild(bubble);
    els.messages.appendChild(node);
    return node;
  }

  function appendErrorMessage(message, question) {
    const node = document.createElement("div");
    node.className = "message message--assistant message--error";
    node.dataset.type = "error";

    const avatar = document.createElement("div");
    avatar.className = "avatar";
    avatar.setAttribute("aria-hidden", "true");
    avatar.textContent = "G";

    const bubble = document.createElement("div");
    bubble.className = "bubble";

    const status = document.createElement("p");
    status.className = "status";
    status.textContent = STATUS_LABELS.error;

    const body = document.createElement("p");
    body.className = "answer-text";
    body.textContent =
      message ||
      "Couldn't reach the assistant. Check your connection and try again.";

    const retry = document.createElement("button");
    retry.type = "button";
    retry.className = "retry";
    retry.textContent = "Try again";
    retry.addEventListener("click", function () {
      sendQuestion(question, { echo: false, removeNode: node });
    });

    bubble.appendChild(status);
    bubble.appendChild(body);
    bubble.appendChild(retry);
    node.appendChild(avatar);
    node.appendChild(bubble);
    els.messages.appendChild(node);
  }

  function splitAnswer(answer) {
    let body = String(answer || "");
    let freshness = "";

    const freshMatch = body.match(
      /\n?Last updated from sources:\s*(\d{4}-\d{2}-\d{2})\s*$/i
    );
    if (freshMatch) {
      freshness = freshMatch[1];
      body = body.slice(0, freshMatch.index);
    }

    body = body.replace(/\s*Source:\s*\[[^\]]*\]\([^)]*\)\.?\s*$/i, "");
    body = body.replace(/\s*\[[^\]]*\]\([^)]*\)\.?\s*$/i, "");
    return { body: body.trim(), freshness: freshness };
  }

  function safeCitation(citation) {
    if (!citation || typeof citation.url !== "string") {
      return null;
    }
    let parsed;
    try {
      parsed = new URL(citation.url);
    } catch (error) {
      return null;
    }
    if (parsed.protocol !== "https:" && parsed.protocol !== "http:") {
      return null;
    }
    return {
      title: String(citation.title || "Approved source"),
      url: parsed.href,
    };
  }

  function markInvalid(message) {
    els.form.classList.add("is-invalid");
    els.input.setAttribute("aria-invalid", "true");
    els.limit.textContent = message;
    els.limit.classList.add("is-error");
  }

  function clearInvalid() {
    els.form.classList.remove("is-invalid");
    els.input.removeAttribute("aria-invalid");
    els.limit.classList.remove("is-error");
    updateLimit();
  }

  function updateLimit() {
    const maxLength = state.meta.max_message_length;
    const length = els.input.value.length;
    if (length >= Math.floor(maxLength * 0.8)) {
      els.limit.textContent = length + "/" + maxLength;
      els.limit.classList.toggle("is-error", length >= maxLength);
    } else if (!els.form.classList.contains("is-invalid")) {
      els.limit.textContent = "";
    }
  }

  function autoResize() {
    els.input.style.height = "auto";
    els.input.style.height =
      Math.min(els.input.scrollHeight, 160) + "px";
  }

  function scrollToBottom() {
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    window.requestAnimationFrame(function () {
      els.chat.scrollTo({
        top: els.chat.scrollHeight,
        behavior: reduced ? "auto" : "smooth",
      });
    });
  }
})();
