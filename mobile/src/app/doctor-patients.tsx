import { useCallback, useState } from "react";
import { ActivityIndicator, RefreshControl, ScrollView, StatusBar, StyleSheet, Text, TextInput, TouchableOpacity, View } from "react-native";
import { useFocusEffect, useRouter } from "expo-router";
import { SafeAreaView } from "react-native-safe-area-context";
import api from "../services/api";
import { clearDoctorSession } from "../services/doctor-auth";

type Patient = { id: number; full_name: string; email: string; granted_at?: string };

export default function DoctorPatientsScreen() {
  const router = useRouter();
  const [patients, setPatients] = useState<Patient[]>([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");

  const loadPatients = useCallback(async (refresh = false) => {
    if (refresh) setRefreshing(true); else setLoading(true);
    setError("");
    try {
      const response = await api.get("/doctor/patients", { params: search.trim() ? { search: search.trim() } : {} });
      setPatients(response.data?.patients || []);
    } catch (requestError: any) {
      if (requestError.response?.status === 401) {
        await clearDoctorSession();
        router.replace("/");
        return;
      }
      setError(requestError.response?.data?.detail || "Unable to load authorized patients.");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [router, search]);

  useFocusEffect(useCallback(() => { void loadPatients(); }, [loadPatients]));

  return (
    <SafeAreaView style={styles.container} edges={["top"]}>
      <StatusBar barStyle="dark-content" />
      <ScrollView contentContainerStyle={styles.content} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => void loadPatients(true)} tintColor="#6658d8" />}>
        <TouchableOpacity onPress={() => router.back()}><Text style={styles.back}>‹ Doctor dashboard</Text></TouchableOpacity>
        <Text style={styles.title}>Authorized patients</Text>
        <Text style={styles.subtitle}>Only patients who have granted you access appear here.</Text>
        <TextInput
          style={styles.search}
          placeholder="Search name or email"
          placeholderTextColor="#9292A3"
          value={search}
          onChangeText={setSearch}
          returnKeyType="search"
          onSubmitEditing={() => void loadPatients()}
        />
        <TouchableOpacity style={styles.searchButton} onPress={() => void loadPatients()}><Text style={styles.searchButtonText}>Search patients</Text></TouchableOpacity>
        {loading ? <View style={styles.centered}><ActivityIndicator size="large" color="#6658d8" /><Text style={styles.subtitle}>Loading patients…</Text></View> : error ? (
          <View style={styles.card}><Text style={styles.patientName}>Patient list unavailable</Text><Text style={styles.subtitle}>{error}</Text><TouchableOpacity style={styles.retry} onPress={() => void loadPatients(true)}><Text style={styles.searchButtonText}>Retry</Text></TouchableOpacity></View>
        ) : patients.length ? patients.map((patient) => (
          <TouchableOpacity
            key={patient.id}
            style={styles.card}
            onPress={() => router.push({ pathname: "/doctor-patient/[patientId]", params: { patientId: String(patient.id) } })}
          >
            <Text style={styles.patientName}>{patient.full_name}</Text>
            <Text style={styles.subtitle}>{patient.email}</Text>
          </TouchableOpacity>
        )) : (
          <View style={styles.empty}><Text style={styles.patientName}>{search.trim() ? "No matching patients" : "No patients have shared records"}</Text><Text style={styles.subtitle}>{search.trim() ? "Try another name or email." : "Patients can grant access from their dashboard using your registered doctor email."}</Text></View>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: "#f5f6fb" },
  content: { paddingHorizontal: 18, paddingTop: 12, paddingBottom: 36 },
  back: { color: "#5145bd", fontWeight: "700", fontSize: 14, marginBottom: 18 },
  title: { color: "#25263b", fontSize: 25, fontWeight: "700" },
  subtitle: { color: "#77798b", fontSize: 13, lineHeight: 19, marginTop: 6 },
  search: { backgroundColor: "#fff", borderWidth: 1, borderColor: "#e2e1ed", borderRadius: 11, paddingHorizontal: 13, paddingVertical: 12, color: "#25263b", marginTop: 20 },
  searchButton: { alignSelf: "flex-end", backgroundColor: "#6658d8", paddingHorizontal: 14, paddingVertical: 10, borderRadius: 9, marginTop: 10, marginBottom: 13 },
  searchButtonText: { color: "#fff", fontSize: 12, fontWeight: "700" },
  card: { backgroundColor: "#fff", borderRadius: 13, padding: 16, marginTop: 10, borderWidth: 1, borderColor: "#e9eaf2" },
  patientName: { color: "#292a3e", fontSize: 15, fontWeight: "700" },
  empty: { backgroundColor: "#fff", borderRadius: 14, padding: 19, alignItems: "center", marginTop: 10 },
  centered: { alignItems: "center", padding: 30 },
  retry: { backgroundColor: "#6658d8", paddingHorizontal: 14, paddingVertical: 10, borderRadius: 9, alignSelf: "flex-start", marginTop: 13 },
});
