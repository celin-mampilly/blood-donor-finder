import ProtectedRoute from "./components/ProtectedRoute";
import { BrowserRouter, Routes, Route } from "react-router-dom";
import LandingPage from "./pages/LandingPage";
import LoginPage from "./pages/LoginPage";
import RegisterPage from "./pages/RegisterPage";
import { ForgotPasswordPage, ResetPasswordPage } from "./pages/PasswordPages";
import { GuidelinesPage, PrivacyPage, TermsPage } from "./pages/InfoPages";
import RespondPage from "./pages/RespondPage";
import DonorLayout from "./pages/donor/DonorLayout";
import DonorDashboard from "./pages/donor/DonorDashboard";
import IncomingRequests from "./pages/donor/IncomingRequests";
import MyProfile from "./pages/donor/MyProfile";
import DonationHistory from "./pages/donor/DonationHistory";
import BadgesPage from "./pages/donor/BadgesPage";
import CertificatePage from "./pages/donor/CertificatePage";
import HospitalLayout from "./pages/hospital/HospitalLayout";
import HospitalDashboard from "./pages/hospital/HospitalDashboard";
import CreateRequest from "./pages/hospital/CreateRequest";
import MyRequests from "./pages/hospital/MyRequests";
import HospitalProfile from "./pages/hospital/HospitalProfile";
import HospitalStock from "./pages/hospital/Stock";
import AdminLayout from "./pages/admin/AdminLayout";
import AdminHospitals from "./pages/admin/AdminHospitals";
import AdminAnalytics from "./pages/admin/AdminAnalytics";
import AdminAlerts from "./pages/admin/AdminAlerts";
import SupportPage from "./pages/SupportPage";
import AdminSupport from "./pages/admin/AdminSupport";
import HospitalCamps from "./pages/hospital/Camps";
import DonorCamps from "./pages/donor/Camps";


export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route path="/forgot-password" element={<ForgotPasswordPage />} />
        <Route path="/reset-password" element={<ResetPasswordPage />} />
        <Route path="/guidelines" element={<GuidelinesPage />} />
        <Route path="/privacy" element={<PrivacyPage />} />
        <Route path="/terms" element={<TermsPage />} />
        <Route path="/respond" element={<RespondPage />} />

        <Route path="/donor" element={<ProtectedRoute role="donor"><DonorLayout /></ProtectedRoute>}>
          <Route index element={<DonorDashboard />} />
          <Route path="requests" element={<IncomingRequests />} />
          <Route path="profile" element={<MyProfile />} />
          <Route path="history" element={<DonationHistory />} />
          <Route path="badges" element={<BadgesPage />} />
          <Route path="certificate/:key" element={<CertificatePage />} />
          <Route path="support" element={<SupportPage />} />
          <Route path="camps" element={<DonorCamps />} />
        </Route>

        <Route path="/hospital" element={<ProtectedRoute role="hospital"><HospitalLayout /></ProtectedRoute>}>
          <Route index element={<HospitalDashboard />} />
          <Route path="requests" element={<MyRequests />} />
          <Route path="requests/new" element={<CreateRequest />} />
          <Route path="support" element={<SupportPage />} />
          <Route path="camps" element={<HospitalCamps />} />
          <Route path="profile" element={<HospitalProfile />} />
          <Route path="stock" element={<HospitalStock />} />
        </Route>

        <Route path="/admin" element={<ProtectedRoute role="admin"><AdminLayout /></ProtectedRoute>}>
          <Route index element={<AdminHospitals />} />
          <Route path="analytics" element={<AdminAnalytics />} />
          <Route path="support" element={<AdminSupport />} />
          <Route path="alerts" element={<AdminAlerts />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
