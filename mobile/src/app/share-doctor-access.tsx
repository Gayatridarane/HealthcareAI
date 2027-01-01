import { useCallback, useState } from "react";
import { ActivityIndicator, Alert, ScrollView, StatusBar, StyleSheet, Text, TextInput, TouchableOpacity, View } from "react-native";
import { useFocusEffect, useRouter } from "expo-router";
import { SafeAreaView } from "react-native-safe-area-context";
import api from "../services/api";

type DoctorConsent = { id: number; full_name: string; email: string; is_active: boolean; granted_at?: string };

export default function ShareDoctorAccessScreen() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [doctors, setDoctors] = useState<DoctorConsent[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const loadDoctors = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const response = await api.get("/access/doctors");
      setDoctors(response.data?.doctors || []);
    } catch (requestError: any) {
      setError(requestError.response?.data?.detail || "Unable to load sharing permissions.");
    } finally {
      setLoading(false);
    }
  }, []);
  useFocusEffect(useCallback(() => { void loadDoctors(); }, [loadDoctors]));

  const grantAccess = async () => {
    const normalized = email.trim().toLowerCase();
    if (!/^\S+@\S+\.\S+$/.test(normalized)) { Alert.alert("Check email", "Enter the email address of a registered doctor."); return; }
    setSaving(true);
    try {
      await api.post("/access/doctors", { doctor_email: normalized });
      setEmail("");
      await loadDoctors();
      Alert.alert("Access granted", "This doctor can now view your shared medical records until you revoke access.");
    } catch (requestError: any) {
      Alert.alert("Could not grant access", requestError.response?.data?.detail || "Please try again.");
    } finally { setSaving(false); }
  };

  const revokeAccess = (doctor: DoctorConsent) => Alert.alert("Revoke access?", `${doctor.full_name} will no longer be able to view your records or ask questions about them.`, [
    { text: "Keep access", style: "cancel" },
    { text: "Revoke", style: "destructive", onPress: async () => {
      try { await api.delete(`/access/doctors/${doctor.id}`); await loadDoctors(); }
      catch (requestError: any) { Alert.alert("Could not revoke access", requestError.response?.data?.detail || "Please try again."); }
    } },
  ]);

  return (
    <SafeAreaView style={styles.container} edges={["top"]}>
      <StatusBar barStyle="dark-content" />
      <ScrollView contentContainerStyle={styles.content}>
        <TouchableOpacity onPress={() => router.back()}><Text style={styles.back}>‹ Patient dashboard</Text></TouchableOpacity>
        <Text style={styles.title}>Share records with a doctor</Text>
        <Text style={styles.subtitle}>Access is granted only to the registered doctor email you enter. You can revoke access at any time.</Text>
        <View style={styles.card}>
          <Text style={styles.label}>Doctor email</Text>
          <TextInput style={styles.input} value={email} onChangeText={setEmail} keyboardType="email-address" autoCapitalize="none" autoCorrect={false} placeholder="doctor@example.com" placeholderTextColor="#9292A3" />
          <TouchableOpacity style={[styles.button, saving && styles.disabled]} disabled={saving} onPress={grantAccess}>{saving ? <ActivityIndicator color="#fff" /> : <Text style={styles.buttonText}>Grant access</Text>}</TouchableOpacity>
        </View>
        <Text style={styles.section}>Doctor permissions</Text>
        {loading ? <View style={styles.loading}><ActivityIndicator color="#6658d8" /><Text style={styles.subtitle}>Loading permissions…</Text></View> : error ? <View style={styles.card}><Text style={styles.subtitle}>{error}</Text><TouchableOpacity style={styles.secondary} onPress={() => void loadDoctors()}><Text style={styles.secondaryText}>Retry</Text></TouchableOpacity></View> : doctors.length ? doctors.map((doctor) => <View key={doctor.id} style={styles.doctorCard}>
          <View style={styles.doctorInfo}><Text style={styles.doctorName}>{doctor.full_name}</Text><Text style={styles.subtitle}>{doctor.email}</Text><Text style={[styles.status, doctor.is_active ? styles.active : styles.revoked]}>{doctor.is_active ? "ACCESS ACTIVE" : "ACCESS REVOKED"}</Text></View>
          {doctor.is_active ? <TouchableOpacity onPress={() => revokeAccess(doctor)} style={styles.revoke}><Text style={styles.revokeText}>Revoke</Text></TouchableOpacity> : null}
        </View>) : <View style={styles.empty}><Text style={styles.doctorName}>No doctors have access</Text><Text style={styles.subtitle}>Grant access to a doctor to let them view your records.</Text></View>}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: "#f5f6fb" },
  content: { paddingHorizontal: 18, paddingTop: 12, paddingBottom: 36 },
  back: { color: "#5145bd", fontWeight: "700", fontSize: 14, marginBottom: 18 },
  title: { color: "#25263b", fontSize: 24, fontWeight: "700" },
  subtitle: { color: "#77798b", fontSize: 13, lineHeight: 19, marginTop: 6 },
  card: { backgroundColor: "#fff", borderRadius: 14, padding: 16, marginTop: 18, borderWidth: 1, borderColor: "#e9eaf2" },
  label: { color: "#33334d", fontSize: 13, fontWeight: "700", marginBottom: 8 },
  input: { borderWidth: 1, borderColor: "#e2e1ed", borderRadius: 10, padding: 12, color: "#292a3e" },
  button: { backgroundColor: "#6658d8", borderRadius: 10, padding: 13, alignItems: "center", marginTop: 12 },
  disabled: { opacity: 0.6 },
  buttonText: { color: "#fff", fontWeight: "700", fontSize: 13 },
  section: { color: "#25263b", fontSize: 17, fontWeight: "700", marginTop: 25, marginBottom: 10 },
  doctorCard: { backgroundColor: "#fff", borderRadius: 13, padding: 14, marginTop: 8, borderWidth: 1, borderColor: "#e9eaf2", flexDirection: "row", alignItems: "center" },
  doctorInfo: { flex: 1 },
  doctorName: { color: "#292a3e", fontSize: 14, fontWeight: "700" },
  status: { fontSize: 10, fontWeight: "700", marginTop: 8 },
  active: { color: "#16834a" },
  revoked: { color: "#77798b" },
  revoke: { paddingHorizontal: 12, paddingVertical: 9, backgroundColor: "#fff0f0", borderRadius: 9, marginLeft: 9 },
  revokeText: { color: "#b33a3a", fontWeight: "700", fontSize: 12 },
  empty: { alignItems: "center", backgroundColor: "#fff", borderRadius: 13, padding: 18 },
  loading: { alignItems: "center", padding: 20 },
  secondary: { alignSelf: "flex-start", paddingVertical: 9 },
  secondaryText: { color: "#5145bd", fontWeight: "700" },
});
