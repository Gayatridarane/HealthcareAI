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

type PatientProfile = {
  id?: number;
  full_name?: string;
  email?: string;
  phone?: string;
  date_of_birth?: string | null;
  gender?: string | null;
  role?: string;
};

type MedicalDocument = {
  id: number;
  original_filename: string;
  processing_status: string;
  upload_date?: string;
  page_count: number;
  chunk_count: number;
};

const QUICK_LINKS = [
  {
    title: "Upload Documents",
    description: "Add a medical PDF to your records",
    route: "/upload-documents",
    symbol: "+",
  },
  {
    title: "Medical History",
    description: "Review information extracted from records",
    route: "/medical-history",
    symbol: "H",
  },
  {
    title: "Recent Reports",
    description: "See uploads and processing status",
    route: "/recent-report",
    symbol: "R",
  },
  {
    title: "AI Assistant",
    description: "Ask questions about your uploaded records",
    route: "/ai-assistant",
    symbol: "AI",
  },
  {
    title: "Doctor access",
    description: "Choose doctors who can view your records",
    route: "/share-doctor-access",
    symbol: "D",
  },
] as const;

function formatDate(value?: string | null): string {
  if (!value) return "Not provided";
  const date = new Date(`${value.slice(0, 10)}T00:00:00`);
  if (Number.isNaN(date.getTime())) return "Not provided";
  return date.toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}

function formatUploadDate(value?: string): string {
  if (!value) return "Upload date unavailable";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Upload date unavailable";
  return `Uploaded ${date.toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  })}`;
}

function statusColor(status: string): string {
  switch (status.toLowerCase()) {
    case "completed":
    case "extracted":
      return "#16834A";
    case "failed":
      return "#C74343";
    case "processing":
    case "pending":
    case "partial":
      return "#A56B08";
    default:
      return "#66677A";
  }
}

export default function PatientDashboard() {
  const router = useRouter();
  const [profile, setProfile] = useState<PatientProfile | null>(null);
  const [documents, setDocuments] = useState<MedicalDocument[]>([]);
  const [documentTotal, setDocumentTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");

  const loadDashboard = useCallback(async (isRefresh = false) => {
    if (isRefresh) setRefreshing(true);
    else setLoading(true);
    setErrorMessage("");

    try {
      const token = await SecureStore.getItemAsync("access_token");
      if (!token) {
        router.replace("/");
        return;
      }

      const [storedProfile, storedName, firstResponse] = await Promise.all([
        SecureStore.getItemAsync("patient_profile"),
        SecureStore.getItemAsync("user_name"),
        api.get("/documents", { params: { limit: 100, offset: 0 } }),
      ]);

      let nextProfile: PatientProfile | null = null;
      if (storedProfile) {
        try {
          nextProfile = JSON.parse(storedProfile) as PatientProfile;
        } catch {
          nextProfile = null;
        }
      }
      if (!nextProfile && storedName) nextProfile = { full_name: storedName };
      setProfile(nextProfile);

      const firstDocuments: MedicalDocument[] =
        firstResponse.data?.documents || [];
      const total = Number(firstResponse.data?.total ?? firstDocuments.length);
      const pages = await Promise.all(
        Array.from(
          { length: Math.ceil(Math.max(0, total - 100) / 100) },
          (_, index) =>
            api.get("/documents", {
              params: { limit: 100, offset: (index + 1) * 100 },
            })
        )
      );
      const allDocuments = [
        ...firstDocuments,
        ...pages.flatMap((response) => response.data?.documents || []),
      ];
      allDocuments.sort((a, b) => {
        const dateDifference =
          new Date(b.upload_date || 0).getTime() -
          new Date(a.upload_date || 0).getTime();
        return dateDifference || b.id - a.id;
      });
      setDocumentTotal(total);
      setDocuments(allDocuments);
    } catch (error: any) {
      const message =
        error.response?.data?.detail ||
        "Unable to load your dashboard. Check your connection and try again.";
      setErrorMessage(typeof message === "string" ? message : "Unable to load your dashboard.");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [router]);

  useFocusEffect(
    useCallback(() => {
      void loadDashboard();
    }, [loadDashboard])
  );

  const handleLogout = () => {
    Alert.alert("Logout", "Are you sure you want to logout?", [
      { text: "Cancel", style: "cancel" },
      {
        text: "Logout",
        style: "destructive",
        onPress: async () => {
          await Promise.all([
            SecureStore.deleteItemAsync("access_token"),
            SecureStore.deleteItemAsync("user_role"),
            SecureStore.deleteItemAsync("user_name"),
            SecureStore.deleteItemAsync("patient_profile"),
          ]);
          router.replace("/");
        },
      },
    ]);
  };

  const completedCount = documents.filter((document) =>
    ["completed", "extracted"].includes(document.processing_status?.toLowerCase())
  ).length;
  const processingCount = documents.filter((document) =>
    ["pending", "processing", "partial"].includes(document.processing_status?.toLowerCase())
  ).length;
  const failedCount = documents.filter(
    (document) => document.processing_status?.toLowerCase() === "failed"
  ).length;
  const pageTotal = documents.reduce((sum, document) => sum + (document.page_count || 0), 0);
  const chunkTotal = documents.reduce((sum, document) => sum + (document.chunk_count || 0), 0);

  if (loading) {
    return (
      <SafeAreaView style={styles.centered}>
        <StatusBar barStyle="dark-content" />
        <ActivityIndicator size="large" color="#6658d8" />
        <Text style={styles.loadingText}>Loading your dashboard...</Text>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container} edges={["top"]}>
      <StatusBar barStyle="dark-content" />
      <ScrollView
        contentContainerStyle={styles.content}
        refreshControl={
          <RefreshControl
            refreshing={refreshing}
            onRefresh={() => void loadDashboard(true)}
            tintColor="#6658d8"
            colors={["#6658d8"]}
          />
        }
      >
        <View style={styles.header}>
          <View>
            <Text style={styles.brand}>HealthCare AI</Text>
            <Text style={styles.subtitle}>Patient dashboard</Text>
          </View>
          <TouchableOpacity style={styles.logoutButton} onPress={handleLogout}>
            <Text style={styles.logoutText}>Log out</Text>
          </TouchableOpacity>
        </View>

        <View style={styles.welcomeCard}>
          <Text style={styles.eyebrow}>YOUR SECURE HEALTH SPACE</Text>
          <Text style={styles.patientName}>
            {profile?.full_name || "Patient"}
          </Text>
          {profile?.email ? <Text style={styles.profileLine}>{profile.email}</Text> : null}
          <View style={styles.profileDetails}>
            {profile?.phone ? <Text style={styles.profileLine}>Phone  {profile.phone}</Text> : null}
            {profile?.date_of_birth ? (
              <Text style={styles.profileLine}>Date of birth  {formatDate(profile.date_of_birth)}</Text>
            ) : null}
            {profile?.gender ? <Text style={styles.profileLine}>Gender  {profile.gender}</Text> : null}
          </View>
          {!profile?.email ? (
            <Text style={styles.profileHint}>
              Sign in again to load the full profile for this account.
            </Text>
          ) : null}
        </View>

        {errorMessage ? (
          <View style={styles.errorCard}>
            <Text style={styles.errorTitle}>Dashboard data unavailable</Text>
            <Text style={styles.errorText}>{errorMessage}</Text>
            <TouchableOpacity
              style={styles.retryButton}
              onPress={() => void loadDashboard(true)}
            >
              <Text style={styles.retryText}>Try again</Text>
            </TouchableOpacity>
          </View>
        ) : (
          <>
            <Text style={styles.sectionTitle}>Your records</Text>
            <View style={styles.statsRow}>
              <View style={styles.statCard}>
                <Text style={styles.statValue}>{documentTotal}</Text>
                <Text style={styles.statLabel}>Documents</Text>
              </View>
              <View style={styles.statCard}>
                <Text style={[styles.statValue, styles.greenText]}>{completedCount}</Text>
                <Text style={styles.statLabel}>Processed</Text>
              </View>
              <View style={styles.statCard}>
                <Text style={[styles.statValue, processingCount > 0 && styles.amberText]}>
                  {processingCount}
                </Text>
                <Text style={styles.statLabel}>In progress</Text>
              </View>
            </View>

            {failedCount > 0 ? (
              <Text style={styles.failedNote}>
                {failedCount} {failedCount === 1 ? "document needs" : "documents need"} attention.
              </Text>
            ) : null}

            <View style={styles.summaryCard}>
              <Text style={styles.summaryTitle}>Medical record summary</Text>
              {documentTotal === 0 ? (
                <Text style={styles.summaryText}>
                  No medical documents have been uploaded yet. Your record summary will appear here after processing.
                </Text>
              ) : (
                <Text style={styles.summaryText}>
                  Your uploaded records contain {pageTotal} {pageTotal === 1 ? "page" : "pages"} and {chunkTotal} searchable text {chunkTotal === 1 ? "chunk" : "chunks"}.
                </Text>
              )}
            </View>

            <View style={styles.sectionHeadingRow}>
              <Text style={styles.sectionTitle}>Recent documents</Text>
              {documents.length > 0 ? (
                <TouchableOpacity onPress={() => router.push("/recent-report")}>
                  <Text style={styles.viewAll}>View all</Text>
                </TouchableOpacity>
              ) : null}
            </View>

            {documents.length === 0 ? (
              <View style={styles.emptyCard}>
                <Text style={styles.emptyTitle}>No reports yet</Text>
                <Text style={styles.emptyText}>
                  Upload a medical PDF to begin building your record.
                </Text>
                <TouchableOpacity
                  style={styles.primaryButton}
                  onPress={() => router.push("/upload-documents")}
                >
                  <Text style={styles.primaryButtonText}>Upload a document</Text>
                </TouchableOpacity>
              </View>
            ) : (
              documents.slice(0, 3).map((document) => (
                <View key={document.id} style={styles.documentCard}>
                  <View style={styles.documentInfo}>
                    <Text style={styles.documentName} numberOfLines={1}>
                      {document.original_filename}
                    </Text>
                    <Text style={styles.documentDate}>
                      {formatUploadDate(document.upload_date)}
                    </Text>
                    <Text style={styles.documentCounts}>
                      {document.page_count || 0} pages  ·  {document.chunk_count || 0} chunks
                    </Text>
                  </View>
                  <Text
                    style={[styles.documentStatus, { color: statusColor(document.processing_status || "") }]}
                  >
                    {(document.processing_status || "pending").toUpperCase()}
                  </Text>
                </View>
              ))
            )}

          </>
        )}
        <Text style={styles.sectionTitle}>Quick access</Text>
        <View style={styles.linksGrid}>
          {QUICK_LINKS.map((link) => (
            <TouchableOpacity
              key={link.title}
              style={styles.linkCard}
              onPress={() => router.push(link.route)}
              activeOpacity={0.78}
            >
              <View style={styles.linkSymbol}>
                <Text style={styles.linkSymbolText}>{link.symbol}</Text>
              </View>
              <Text style={styles.linkTitle}>{link.title}</Text>
              <Text style={styles.linkDescription}>{link.description}</Text>
            </TouchableOpacity>
          ))}
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: "#f5f6fb" },
  centered: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: "#f5f6fb",
  },
  content: { paddingHorizontal: 18, paddingTop: 12, paddingBottom: 36 },
  loadingText: { color: "#626477", marginTop: 12, fontSize: 14 },
  header: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 18,
  },
  brand: { color: "#23243a", fontSize: 22, fontWeight: "700" },
  subtitle: { color: "#77798b", fontSize: 13, marginTop: 3 },
  logoutButton: {
    paddingHorizontal: 14,
    paddingVertical: 9,
    borderRadius: 10,
    backgroundColor: "#ecebfa",
  },
  logoutText: { color: "#5145bd", fontWeight: "700", fontSize: 13 },
  welcomeCard: {
    backgroundColor: "#6658d8",
    padding: 20,
    borderRadius: 18,
    marginBottom: 22,
  },
  eyebrow: { color: "#ddd9ff", fontSize: 10, letterSpacing: 1, fontWeight: "700" },
  patientName: { color: "#fff", fontSize: 25, fontWeight: "700", marginTop: 7 },
  profileDetails: { marginTop: 9, gap: 4 },
  profileLine: { color: "#f2f0ff", fontSize: 12, marginTop: 7 },
  profileHint: { color: "#f2f0ff", fontSize: 12, lineHeight: 18, marginTop: 12 },
  sectionTitle: { color: "#25263b", fontSize: 18, fontWeight: "700", marginBottom: 12 },
  statsRow: { flexDirection: "row", gap: 9, marginBottom: 13 },
  statCard: {
    flex: 1,
    backgroundColor: "#fff",
    borderRadius: 13,
    paddingVertical: 14,
    paddingHorizontal: 10,
    borderWidth: 1,
    borderColor: "#e9eaf2",
  },
  statValue: { color: "#6658d8", fontSize: 23, fontWeight: "700" },
  statLabel: { color: "#747587", fontSize: 11, marginTop: 4 },
  greenText: { color: "#16834a" },
  amberText: { color: "#a56b08" },
  failedNote: { color: "#a53b3b", fontSize: 12, marginBottom: 12 },
  summaryCard: {
    backgroundColor: "#eeedfb",
    padding: 16,
    borderRadius: 14,
    marginBottom: 22,
  },
  summaryTitle: { color: "#38316e", fontSize: 14, fontWeight: "700" },
  summaryText: { color: "#5d5c73", fontSize: 13, lineHeight: 20, marginTop: 6 },
  sectionHeadingRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
  },
  viewAll: { color: "#5145bd", fontSize: 12, fontWeight: "700", marginBottom: 12 },
  emptyCard: {
    backgroundColor: "#fff",
    borderRadius: 14,
    padding: 18,
    alignItems: "center",
    marginBottom: 22,
    borderWidth: 1,
    borderColor: "#e9eaf2",
  },
  emptyTitle: { color: "#292a3e", fontSize: 15, fontWeight: "700" },
  emptyText: { color: "#747587", textAlign: "center", fontSize: 12, lineHeight: 18, marginTop: 6 },
  primaryButton: { backgroundColor: "#6658d8", borderRadius: 10, paddingHorizontal: 15, paddingVertical: 11, marginTop: 14 },
  primaryButtonText: { color: "#fff", fontWeight: "700", fontSize: 13 },
  documentCard: {
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: "#fff",
    padding: 14,
    borderRadius: 13,
    marginBottom: 9,
    borderWidth: 1,
    borderColor: "#e9eaf2",
  },
  documentInfo: { flex: 1, paddingRight: 8 },
  documentName: { color: "#292a3e", fontWeight: "700", fontSize: 13 },
  documentDate: { color: "#747587", fontSize: 11, marginTop: 5 },
  documentCounts: { color: "#747587", fontSize: 11, marginTop: 4 },
  documentStatus: { fontSize: 10, fontWeight: "700", maxWidth: 92, textAlign: "right" },
  linksGrid: { flexDirection: "row", flexWrap: "wrap", gap: 10 },
  linkCard: {
    width: "48%",
    flexGrow: 1,
    minHeight: 132,
    backgroundColor: "#fff",
    borderRadius: 14,
    padding: 14,
    borderWidth: 1,
    borderColor: "#e9eaf2",
  },
  linkSymbol: {
    width: 31,
    height: 31,
    alignItems: "center",
    justifyContent: "center",
    borderRadius: 10,
    backgroundColor: "#eeedfb",
    marginBottom: 9,
  },
  linkSymbolText: { color: "#5145bd", fontWeight: "700", fontSize: 14 },
  linkTitle: { color: "#292a3e", fontWeight: "700", fontSize: 13 },
  linkDescription: { color: "#747587", fontSize: 11, lineHeight: 16, marginTop: 5 },
  errorCard: { backgroundColor: "#fff", borderRadius: 14, padding: 18, borderWidth: 1, borderColor: "#f0d5d5" },
  errorTitle: { color: "#a53b3b", fontSize: 15, fontWeight: "700" },
  errorText: { color: "#676879", fontSize: 13, lineHeight: 19, marginTop: 6 },
  retryButton: { alignSelf: "flex-start", backgroundColor: "#6658d8", paddingHorizontal: 14, paddingVertical: 10, borderRadius: 9, marginTop: 14 },
  retryText: { color: "#fff", fontWeight: "700", fontSize: 12 },
});
