import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { ProtectedRoute } from "./components/ProtectedRoute";
import { AuthProvider, getHomeRouteForRole, useAuth } from "./contexts/AuthContext";
import { AdminDashboardPage } from "./pages/AdminDashboardPage";
import { ConferencePage } from "./pages/ConferencePage";
import { EvaluatorSelectPage } from "./pages/EvaluatorSelectPage";
import { EvaluatorStationPage } from "./pages/EvaluatorStationPage";
import { ExamWizardPage } from "./pages/ExamWizardPage";
import { LoginPage } from "./pages/LoginPage";
import { ProfessorDashboardPage } from "./pages/ProfessorDashboardPage";
import { StudentDashboardPage } from "./pages/StudentDashboardPage";
import { StudentExamDetailPage } from "./pages/StudentExamDetailPage";
import { UnauthorizedPage } from "./pages/UnauthorizedPage";

function HomeRedirect() {
  const { user, isLoading } = useAuth();
  if (isLoading) return null;
  if (!user) return <Navigate to="/login" replace />;
  return <Navigate to={getHomeRouteForRole(user.role)} replace />;
}

export function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<HomeRedirect />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/nao-autorizado" element={<UnauthorizedPage />} />

          <Route
            path="/admin"
            element={
              <ProtectedRoute allowedRoles={["ADMIN"]}>
                <AdminDashboardPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/professor"
            element={
              <ProtectedRoute allowedRoles={["ADMIN", "PROFESSOR"]}>
                <ProfessorDashboardPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/professor/osce/:examId"
            element={
              <ProtectedRoute allowedRoles={["ADMIN", "PROFESSOR"]}>
                <ExamWizardPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/professor/osce/:examId/conferencia"
            element={
              <ProtectedRoute allowedRoles={["ADMIN", "PROFESSOR"]}>
                <ConferencePage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/avaliar"
            element={
              <ProtectedRoute allowedRoles={["ADMIN", "PROFESSOR"]}>
                <EvaluatorSelectPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/avaliar/:examId/estacao/:stationId"
            element={
              <ProtectedRoute allowedRoles={["ADMIN", "PROFESSOR"]}>
                <EvaluatorStationPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/estudante"
            element={
              <ProtectedRoute allowedRoles={["ADMIN", "STUDENT"]}>
                <StudentDashboardPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/estudante/osce/:examId"
            element={
              <ProtectedRoute allowedRoles={["ADMIN", "STUDENT"]}>
                <StudentExamDetailPage />
              </ProtectedRoute>
            }
          />

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}

export default App;
