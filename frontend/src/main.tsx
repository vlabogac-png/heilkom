import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { AuthProvider } from "./auth/AuthContext";
import { AppRouter } from "./app/AppRouter";
import { AppErrorBoundary } from "./components/error/AppErrorBoundary";
import "./app/globals.css";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <AuthProvider>
      <BrowserRouter>
        <AppErrorBoundary>
          <AppRouter />
        </AppErrorBoundary>
      </BrowserRouter>
    </AuthProvider>
  </React.StrictMode>
);
