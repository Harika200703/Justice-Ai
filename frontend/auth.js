const API_BASE_URL = (window.JUSTICE_AI_CONFIG?.API_BASE_URL || "http://127.0.0.1:8000").replace(/\/+$/, "");
const TOKEN_KEY = "justice_ai_token";

document.addEventListener("DOMContentLoaded", () => {
  const $ = id => document.getElementById(id);
  const form = $("authForm");
  const card = $("authCard");
  const title = $("formTitle");
  const subtitle = $("formSubtitle");
  const submitButton = $("submitButton");
  const switchText = $("switchMode");
  const nameField = $("nameField");
  const confirmField = $("confirmField");
  const loginOptions = $("loginOptions");
  const password = $("password");
  const confirmPassword = $("confirmPassword");
  if (!form || !submitButton || !switchText) return;
  let isRegister = false;
  let busy = false;

  // Connect the existing link without changing the login page design.
  const forgot = $("forgotPassword");
  if (forgot) forgot.href = "forgot-password.html";

  function setMode(registerMode) {
    isRegister = registerMode;
    card?.classList.toggle("register-mode", isRegister);
    if (title) {
      title.replaceChildren(document.createTextNode(isRegister ? "Create your account" : "Welcome back"));
      const dot = document.createElement("span");
      dot.textContent = ".";
      title.append(dot);
    }
    if (subtitle) subtitle.textContent = isRegister ? "Create an account to access your legal intelligence workspace." : "Sign in to continue your legal journey.";
    const label = submitButton.querySelector("span");
    if (label) label.textContent = isRegister ? "Create your account" : "Sign in to your account";
    else submitButton.textContent = isRegister ? "Create your account" : "Sign in to your account";
    if (nameField) nameField.hidden = true;
    if (confirmField) confirmField.hidden = !isRegister;
    if (confirmPassword) confirmPassword.required = isRegister;
    if (loginOptions) loginOptions.hidden = isRegister;
    const passwordLabel = document.querySelector('label[for="password"]');
    if (passwordLabel) passwordLabel.textContent = isRegister ? "Create password" : "Password";
    if (password) password.autocomplete = isRegister ? "new-password" : "current-password";
    const switchButton = document.createElement("button");
    switchButton.type = "button";
    switchButton.id = "switchAuth";
    switchButton.textContent = isRegister ? "Sign in" : "Create an account";
    switchButton.addEventListener("click", () => { if (!busy) setMode(!isRegister); });
    switchText.replaceChildren(document.createTextNode(isRegister ? "Already have an account? " : "New to Justice AI? "), switchButton);
    const message = $("formMessage");
    if (message) { message.textContent = ""; message.style.display = "none"; }
    form.reset();
  }

  function showMessage(message, type = "error") {
    const element = $("formMessage");
    if (!element) { alert(message); return; }
    element.textContent = message;
    element.style.display = "block";
    element.style.color = type === "success" ? "#15803d" : "#dc2626";
    element.style.background = type === "success" ? "#f0fdf4" : "#fff7f6";
    element.style.borderColor = type === "success" ? "#bbf7d0" : "#f0cfca";
  }

  setMode(false);
  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (busy) return;
    const email = $("email")?.value.trim() || "";
    const passwordValue = password?.value || "";
    if (!email || !passwordValue) { showMessage("Please enter your email and password."); return; }
    if (isRegister && (passwordValue.length < 8 || passwordValue.length > 128)) { showMessage("Your password must contain 8 to 128 characters."); return; }
    if (isRegister && passwordValue !== confirmPassword?.value) { showMessage("Passwords do not match."); return; }
    const registering = isRegister;
    busy = true;
    submitButton.disabled = true;
    const label = submitButton.querySelector("span");
    if (label) label.textContent = registering ? "Creating account..." : "Signing in...";
    try {
      const response = await fetch(API_BASE_URL + (registering ? "/api/auth/register" : "/api/auth/login"), {
        method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({email, password: passwordValue})
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Authentication failed. Check your input and try again.");
      if (registering) {
        setMode(false);
        if ($("email")) $("email").value = email;
        showMessage("Account created successfully! You can now sign in.", "success");
        return;
      }
      const token = data.access_token || data.token || data.accessToken;
      if (!token) throw new Error("The backend did not return a login token.");
      // Preserve the existing workspace token storage convention.
      sessionStorage.setItem(TOKEN_KEY, token);
      localStorage.setItem(TOKEN_KEY, token);
      window.location.href = "overview.html";
    } catch (error) {
      showMessage(error.message || "Authentication failed. Please try again.");
    } finally {
      busy = false;
      submitButton.disabled = false;
      if (label && document.contains(label)) label.textContent = isRegister ? "Create your account" : "Sign in to your account";
    }
  });
});
