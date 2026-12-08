import { useMsal } from "@azure/msal-react";
import { loginRequest } from "../authConfig";

function LoginPage() {
  const { instance } = useMsal();

  const handleLogin = async () => {
    try {
      await instance.loginRedirect(loginRequest);
    } catch (error) {
      console.error("Microsoft Entra login failed:", error);
    }
  };

  return (
    <main className="login-page">
      <section className="login-card">
        <h1>Organization Policy Assistant</h1>

        <p>
          Sign in with your organization account to access the policy assistant.
        </p>

        <button type="button" onClick={handleLogin}>
          Sign in with Microsoft
        </button>
      </section>
    </main>
  );
}

export default LoginPage;
