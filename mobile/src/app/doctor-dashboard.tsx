import { useCallback, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  RefreshControl,
  ScrollView,
  StatusBar,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from "react-native";
import { useFocusEffect, useRouter } from "expo-router";
import * as SecureStore from "expo-secure-store";
import { SafeAreaView } from "react-native-safe-area-context";
import api from "../services/api";
import { clearDoctorSession } from "../services/doctor-auth";

type Doctor = { full_name?: string; email?: string; phone?: string };
type Report = {
  id: number;
  patient_id: number;
  patient_name: string;
  original_filename: string;
  processing_status: string;
  upload_date?: string;
};
type Dashboard = {
  doctor: Doctor;
  authorized_patient_count: number;
  authorized_document_count: number;
  recent_access_history_available: boolean;
  recent_reports: Report[];
};

function displayDate(value?: string): string {
  if (!value) return "Date unavailable";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime())
    ? "Date unavailable"
    : parsed.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" });
}

export default function DoctorDashboard() {
  const router = useRouter();
  const [dashboard, setDashboard] = useState<Dashboard | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");

  const loadDashboard = useCallback(async (refresh = false) => {
    if (refresh) setRefreshing(true);
    else setLoading(true);
    setErrorMessage("");
    try {
      const response = await api.get<Dashboard>("/doctor/dashboard");
      setDashboard(response.data);
      await SecureStore.setItemAsync("doctor_profile", JSON.stringify(response.data.doctor));
      await SecureStore.setItemAsync("user_name", response.data.doctor.full_name || "Doctor");
    } catch (error: any) {
      if (error.response?.status === 401) {
        await clearDoctorSession();
        router.replace("/");
        return;
      }
      setErrorMessage(error.response?.data?.detail || "Unable to load the doctor dashboard. Check your connection and retry.");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [router]);

  useFocusEffect(useCallback(() => { void loadDashboard(); }, [loadDashboard]));

  const logout = () => Alert.alert("Log out", "Are you sure you want to log out?", [
    { text: "Cancel", style: "cancel" },
    {
      text: "Log out",
      style: "destructive",
      onPress: async () => {
        await clearDoctorSession();
        router.replace("/");
      },
    },
  ]);

  if (loading) return <SafeAreaView style={styles.centered}><StatusBar barStyle="dark-content" /><ActivityIndicator size="large" color="#6658d8" /><Text style={styles.muted}>Loading doctor dashboard…</Text></SafeAreaView>;

  return (
    <SafeAreaView style={styles.container} edges={["top"]}>
      <StatusBar barStyle="dark-content" />
      <ScrollView
        contentContainerStyle={styles.content}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => void loadDashboard(true)} tintColor="#6658d8" colors={["#6658d8"]} />}
      >
        <View style={styles.header}>
          <View><Text style={styles.brand}>HealthCare AI</Text><Text style={styles.muted}>Doctor dashboard</Text></View>
          <TouchableOpacity style={styles.logout} onPress={logout}><Text style={styles.logoutText}>Log out</Text></TouchableOpacity>
        </View>

        {errorMessage ? (
          <View style={styles.errorCard}>
            <Text style={styles.cardTitle}>Dashboard data unavailable</Text>
            <Text style={styles.body}>{errorMessage}</Text>
            <TouchableOpacity style={styles.primaryButton} onPress={() => void loadDashboard(true)}><Text style={styles.primaryText}>Retry</Text></TouchableOpacity>
          </View>
        ) : dashboard ? (
          <>
            <View style={styles.welcome}>
              <Text style={styles.eyebrow}>DOCTOR WORKSPACE</Text>
              <Text style={styles.name}>{dashboard.doctor.full_name || "Doctor"}</Text>
              {dashboard.doctor.email ? <Text style={styles.welcomeText}>{dashboard.doctor.email}</Text> : null}
              {dashboard.doctor.phone ? <Text style={styles.welcomeText}>Phone  {dashboard.doctor.phone}</Text> : null}
            </View>

            <Text style={styles.sectionTitle}>Practice overview</Text>
            <View style={styles.statsRow}>
              <View style={styles.summaryCard}>
                <Text style={styles.statValue}>{dashboard.authorized_patient_count}</Text>
                <Text style={styles.body}>Authorized patients</Text>
              </View>
              <View style={styles.summaryCard}>
                <Text style={styles.statValue}>{dashboard.authorized_document_count}</Text>
                <Text style={styles.body}>Shared reports</Text>
              </View>
            </View>

            <TouchableOpacity style={styles.actionCard} onPress={() => router.push("/doctor-patients")}>
              <Text style={styles.actionTitle}>Authorized patients</Text>
              <Text style={styles.body}>Search and review records shared with you</Text>
            </TouchableOpacity>

            <Text style={styles.sectionTitle}>Recent medical reports</Text>
            {dashboard.recent_reports.length ? dashboard.recent_reports.map((report) => (
              <TouchableOpacity key={report.id} style={styles.reportCard} onPress={() => router.push({ pathname: "/doctor-patient/[patientId]", params: { patientId: String(report.patient_id) } })}>
                <Text style={styles.reportName} numberOfLines={1}>{report.original_filename}</Text>
                <Text style={styles.body}>{report.patient_name} · {displayDate(report.upload_date)}</Text>
                <Text style={styles.status}>{report.processing_status.toUpperCase()}</Text>
              </TouchableOpacity>
            )) : (
              <View style={styles.emptyCard}><Text style={styles.cardTitle}>No shared reports yet</Text><Text style={styles.body}>Recent reports appear here after a patient grants you access.</Text></View>
            )}
            <Text style={styles.note}>Recently accessed patient history is not tracked by this system.</Text>
          </>
        ) : null}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: "#f5f6fb" },
  centered: { flex: 1, alignItems: "center", justifyContent: "center", backgroundColor: "#f5f6fb" },
  content: { paddingHorizontal: 18, paddingTop: 12, paddingBottom: 36 },
  header: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: 18 },
  brand: { color: "#23243a", fontSize: 22, fontWeight: "700" },
  muted: { color: "#77798b", fontSize: 13, marginTop: 4 },
  logout: { paddingHorizontal: 14, paddingVertical: 9, borderRadius: 10, backgroundColor: "#ecebfa" },
  logoutText: { color: "#5145bd", fontWeight: "700", fontSize: 13 },
  welcome: { backgroundColor: "#6658d8", padding: 20, borderRadius: 18, marginBottom: 22 },
  eyebrow: { color: "#ddd9ff", fontSize: 10, letterSpacing: 1, fontWeight: "700" },
  name: { color: "#fff", fontSize: 25, fontWeight: "700", marginTop: 7 },
  welcomeText: { color: "#f2f0ff", fontSize: 12, marginTop: 8 },
  sectionTitle: { color: "#25263b", fontSize: 18, fontWeight: "700", marginBottom: 12, marginTop: 5 },
  summaryCard: { flex: 1, backgroundColor: "#fff", borderRadius: 14, padding: 16, borderWidth: 1, borderColor: "#e9eaf2", marginBottom: 12 },
  statsRow: { flexDirection: "row", gap: 10 },
  statValue: { color: "#6658d8", fontSize: 26, fontWeight: "700" },
  body: { color: "#747587", fontSize: 12, lineHeight: 18, marginTop: 5 },
  actionCard: { backgroundColor: "#eeedfb", padding: 16, borderRadius: 14, marginBottom: 20 },
  actionTitle: { color: "#38316e", fontSize: 15, fontWeight: "700" },
  reportCard: { backgroundColor: "#fff", padding: 14, borderRadius: 13, marginBottom: 9, borderWidth: 1, borderColor: "#e9eaf2" },
  reportName: { color: "#292a3e", fontWeight: "700", fontSize: 13 },
  status: { color: "#5145bd", fontSize: 10, fontWeight: "700", marginTop: 7 },
  emptyCard: { backgroundColor: "#fff", borderRadius: 14, padding: 18, borderWidth: 1, borderColor: "#e9eaf2" },
  cardTitle: { color: "#292a3e", fontSize: 15, fontWeight: "700" },
  note: { color: "#77798b", fontSize: 11, marginTop: 18, lineHeight: 16 },
  errorCard: { backgroundColor: "#fff", borderRadius: 14, padding: 18, borderWidth: 1, borderColor: "#f0d5d5" },
  primaryButton: { backgroundColor: "#6658d8", borderRadius: 10, paddingHorizontal: 15, paddingVertical: 11, marginTop: 14, alignSelf: "flex-start" },
  primaryText: { color: "#fff", fontWeight: "700", fontSize: 13 },
});
