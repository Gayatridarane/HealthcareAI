
import { useState } from "react";
import {
  ActivityIndicator,
  Alert,
  KeyboardAvoidingView,
  Platform,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";
import { useRouter } from "expo-router";
import * as SecureStore from "expo-secure-store";
import api from "../services/api";

export default function LoginScreen() {
  const router = useRouter();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<"patient" | "doctor">("patient");
  const [loading, setLoading] = useState(false);

  const handleLogin = async () => {
    if (!email.trim() || !password) {
      Alert.alert("Missing details", "Enter your email and password.");
      return;
    }

    try {
      setLoading(true);

      const response = await api.post("/auth/login", {
        email: email.trim().toLowerCase(),
        password,
        role,
      });

      const { access_token, user } = response.data;

      await SecureStore.setItemAsync("access_token", access_token);
      await SecureStore.setItemAsync("user_role", user.role);
      await SecureStore.setItemAsync("user_name", user.full_name);
      if (user.role === "patient") {
        await SecureStore.setItemAsync("patient_profile", JSON.stringify(user));
        await SecureStore.deleteItemAsync("doctor_profile");
        router.replace("/patient-dashboard");
      } else {
        await SecureStore.setItemAsync("doctor_profile", JSON.stringify(user));
        await SecureStore.deleteItemAsync("patient_profile");
        router.replace("/doctor-dashboard");
      }
    } catch (error: any) {
      Alert.alert(
        "Login failed",
        error.response?.data?.detail || "Unable to login. Please try again."
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <KeyboardAvoidingView
      style={styles.container}
      behavior={Platform.OS === "ios" ? "padding" : undefined}
    >
      <ScrollView contentContainerStyle={styles.content}>
        <Text style={styles.logo}>🏥</Text>
        <Text style={styles.title}>HealthCare AI</Text>
        <Text style={styles.subtitle}>Your Medical History Assistant</Text>

        <View style={styles.card}>
          <Text style={styles.heading}>Welcome Back</Text>
          <Text style={styles.description}>Login to your account</Text>

          <Text style={styles.label}>Login as</Text>

          <View style={styles.roleContainer}>
            <TouchableOpacity
              style={[
                styles.roleButton,
                role === "patient" && styles.selectedRole,
              ]}
              onPress={() => setRole("patient")}
            >
              <Text
                style={[
                  styles.roleText,
                  role === "patient" && styles.selectedRoleText,
                ]}
              >
                Patient
              </Text>
            </TouchableOpacity>

            <TouchableOpacity
              style={[
                styles.roleButton,
                role === "doctor" && styles.selectedRole,
              ]}
              onPress={() => setRole("doctor")}
            >
              <Text
                style={[
                  styles.roleText,
                  role === "doctor" && styles.selectedRoleText,
                ]}
              >
                Doctor
              </Text>
            </TouchableOpacity>
          </View>

          <Text style={styles.label}>Email Address</Text>
          <TextInput
            style={styles.input}
            placeholder="Enter your email"
            placeholderTextColor="#999"
            value={email}
            onChangeText={setEmail}
            keyboardType="email-address"
            autoCapitalize="none"
            autoCorrect={false}
          />

          <Text style={styles.label}>Password</Text>
          <TextInput
            style={styles.input}
            placeholder="Enter your password"
            placeholderTextColor="#999"
            value={password}
            onChangeText={setPassword}
            secureTextEntry
          />

          <TouchableOpacity
            style={styles.loginButton}
            onPress={handleLogin}
            disabled={loading}
          >
            {loading ? (
              <ActivityIndicator color="#FFFFFF" />
            ) : (
              <Text style={styles.loginText}>Login</Text>
            )}
          </TouchableOpacity>

          <TouchableOpacity
            onPress={() =>
              router.push(role === "patient" ? "/register" : "/doctor-register")
            }
          >
            <Text style={styles.registerText}>
              {role === "patient"
                ? "New User? Create Patient Account"
                : "New Doctor? Register Account"}
            </Text>
          </TouchableOpacity>
          {role === "doctor" && (
            <Text style={styles.pendingNote}>
              Doctor accounts require administrator verification before login.
            </Text>
          )}
        </View>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: "#F5F7FF" },
  content: { flexGrow: 1, justifyContent: "center", padding: 22 },
  logo: { fontSize: 48, textAlign: "center" },
  title: {
    fontSize: 28,
    fontWeight: "bold",
    color: "#25254A",
    textAlign: "center",
    marginTop: 10,
  },
  subtitle: {
    color: "#77778A",
    textAlign: "center",
    marginTop: 6,
    marginBottom: 25,
  },
  card: {
    backgroundColor: "#FFFFFF",
    padding: 22,
    borderRadius: 18,
    elevation: 3,
  },
  heading: { fontSize: 22, fontWeight: "bold", color: "#25254A" },
  description: { color: "#77778A", marginTop: 5, marginBottom: 20 },
  label: { color: "#25254A", fontWeight: "600", marginBottom: 8, marginTop: 12 },
  roleContainer: { flexDirection: "row", gap: 10 },
  roleButton: {
    flex: 1,
    padding: 13,
    borderWidth: 1,
    borderColor: "#DDD",
    borderRadius: 10,
    alignItems: "center",
  },
  selectedRole: { backgroundColor: "#6256D9", borderColor: "#6256D9" },
  roleText: { color: "#555", fontWeight: "bold" },
  selectedRoleText: { color: "#FFFFFF" },
  input: {
    borderWidth: 1,
    borderColor: "#DDD",
    borderRadius: 10,
    padding: 13,
    color: "#25254A",
    marginBottom: 8,
  },
  loginButton: {
    backgroundColor: "#6256D9",
    padding: 15,
    borderRadius: 10,
    alignItems: "center",
    marginTop: 22,
  },
  loginText: { color: "#FFFFFF", fontWeight: "bold", fontSize: 16 },
  registerText: {
    textAlign: "center",
    color: "#6256D9",
    marginTop: 20,
    fontWeight: "600",
  },
  pendingNote: {
    textAlign: "center",
    color: "#77778A",
    fontSize: 12,
    marginTop: 8,
  },
});
