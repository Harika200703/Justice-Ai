window.JUSTICE_AI_CONFIG = {
    API_BASE_URL: ["localhost", "127.0.0.1"].includes(
        window.location.hostname
    )
        ? "http://127.0.0.1:8000"
        : "https://justice-ai-backend-dur4.onrender.com"
};