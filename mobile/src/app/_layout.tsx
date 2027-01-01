import { DarkTheme, DefaultTheme, Stack, ThemeProvider, useRouter, useSegments } from "expo-router";
import { useColorScheme } from "react-native";
import { useEffect } from "react";
import * as SecureStore from "expo-secure-store";

const PATIENT_ROUTES = new Set([
  "patient-dashboard",
  "upload-documents",
  "medical-history",
  "recent-report",
  "ai-assistant",
  "share-doctor-access",
]);
const DOCTOR_ROUTES = new Set(["doctor-dashboard", "doctor-patients", "doctor-patient", "doctor-document"]);

export default function RootLayout() {
  const colorScheme = useColorScheme();
  const router = useRouter();
  const segments = useSegments();
  const route = segments[0] || "";

  useEffect(() => {
    let active = true;
    const checkRole = async () => {
      const isPatientRoute = PATIENT_ROUTES.has(route);
      const isDoctorRoute = DOCTOR_ROUTES.has(route);
      if (!isPatientRoute && !isDoctorRoute) return;

      const [token, role] = await Promise.all([
        SecureStore.getItemAsync("access_token"),
        SecureStore.getItemAsync("user_role"),
      ]);
      if (!active) return;
      if (!token || !role) {
        router.replace("/");
      } else if (isPatientRoute && role !== "patient") {
        router.replace(role === "doctor" ? "/doctor-dashboard" : "/");
      } else if (isDoctorRoute && role !== "doctor") {
        router.replace(role === "patient" ? "/patient-dashboard" : "/");
      }
    };
    void checkRole();
    return () => { active = false; };
  }, [route, router]);

  return (
    <ThemeProvider value={colorScheme === "dark" ? DarkTheme : DefaultTheme}>
      <Stack
        screenOptions={{
          headerShown: false,
        }}
      />
    </ThemeProvider>
  );
}
