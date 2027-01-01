
import api from "../services/api";
import * as SecureStore from "expo-secure-store";
import axios from "axios";

import { useRouter } from "expo-router";
import { useState } from "react";
import {
  Alert,
  ScrollView,
  StatusBar,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";

import { SafeAreaView } from "react-native-safe-area-context";

export default function LoginScreen() {
  const router = useRouter();

  const [role, setRole] = useState("Patient");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);

  // LOGIN API
  const handleLogin = async () => {
    if (!email.trim() || !password) {
      Alert.alert("Required", "Please enter email and password.");
      return;
    }

    try {
      setLoading(true);

      const response = await api.post("/auth/login", {
        email: email.trim().toLowerCase(),
        password: password,
        role: role.toLowerCase(),
      });

      const { access_token, user } = response.data;

      // Securely store login information
      await SecureStore.setItemAsync("access_token", access_token);
      await SecureStore.setItemAsync("user_role", user.role);
      await SecureStore.setItemAsync("user_name", user.full_name);
      if (user.role === "patient") {
        await SecureStore.setItemAsync("patient_profile", JSON.stringify(user));
        await SecureStore.deleteItemAsync("doctor_profile");
      } else {
        await SecureStore.setItemAsync("doctor_profile", JSON.stringify(user));
        await SecureStore.deleteItemAsync("patient_profile");
      }

      // Navigate based on user role
      if (user.role === "patient") {
        router.replace("/patient-dashboard");
      } else {
        router.replace("/doctor-dashboard");
      }

    } catch (error) {
      if (axios.isAxiosError(error)) {
        const message =
          error.response?.data?.detail ||
          "Unable to connect to the server. Please try again.";

        Alert.alert("Login Failed", message);
      } else {
        Alert.alert("Error", "Something went wrong.");
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <SafeAreaView style={styles.container}>
      <StatusBar barStyle="dark-content" />

      <ScrollView
        contentContainerStyle={styles.scrollContainer}
        keyboardShouldPersistTaps="handled"
      >
        {/* HEADER */}
        <View style={styles.header}>
          <View style={styles.logo}>
            <Text style={styles.logoText}>+</Text>
          </View>

          <Text style={styles.appName}>HealthCare AI</Text>

          <Text style={styles.subtitle}>
            Your Medical History, Connected
          </Text>
        </View>

        {/* LOGIN CARD */}
        <View style={styles.card}>
          <Text style={styles.title}>Welcome Back!</Text>

          <Text style={styles.description}>
            Login to access your medical records securely.
          </Text>

          {/* ROLE SELECTION */}
          <Text style={styles.label}>Login As</Text>

          <View style={styles.roleContainer}>
            {["Patient", "Doctor"].map((item) => (
              <TouchableOpacity
                key={item}
                style={[
                  styles.roleButton,
                  role === item && styles.activeRole,
                ]}
                onPress={() => setRole(item)}
              >
                <Text
                  style={[
                    styles.roleText,
                    role === item && styles.activeRoleText,
                  ]}
                >
                  {item}
                </Text>
              </TouchableOpacity>
            ))}
          </View>

          {/* EMAIL */}
          <Text style={styles.label}>Email Address</Text>

          <TextInput
            style={styles.input}
            placeholder="Enter your email"
            placeholderTextColor="#999"
            keyboardType="email-address"
            autoCapitalize="none"
            autoCorrect={false}
            value={email}
            onChangeText={setEmail}
          />

          {/* PASSWORD */}
          <Text style={styles.label}>Password</Text>

          <TextInput
            style={styles.input}
            placeholder="Enter your password"
            placeholderTextColor="#999"
            secureTextEntry
            value={password}
            onChangeText={setPassword}
          />

          {/* FORGOT PASSWORD */}
          <TouchableOpacity
            style={styles.forgotButton}
            onPress={() =>
              Alert.alert(
                "Forgot Password",
                "Password recovery will be implemented later."
              )
            }
          >
            <Text style={styles.forgotText}>
              Forgot Password?
            </Text>
          </TouchableOpacity>

          {/* LOGIN BUTTON */}
          <TouchableOpacity
            style={[
              styles.loginButton,
              loading && styles.disabledButton,
            ]}
            onPress={handleLogin}
            disabled={loading}
          >
            <Text style={styles.loginButtonText}>
              {loading ? "Logging in..." : "Login"}
            </Text>
          </TouchableOpacity>

          {/* REGISTER LINK */}
          <View style={styles.registerContainer}>
            <Text style={styles.registerText}>
              New User?{" "}
            </Text>

            <TouchableOpacity
              onPress={() =>
                router.push(
                  role === "Patient" ? "/register" : "/doctor-register"
                )
              }
            >
              <Text style={styles.registerLink}>
                {role === "Patient"
                  ? "Create Patient Account"
                  : "Register as Doctor"}
              </Text>
            </TouchableOpacity>
          </View>
          {role === "Doctor" && (
            <Text style={styles.pendingNote}>
              Doctor accounts require administrator verification before login.
            </Text>
          )}
        </View>

        {/* FOOTER */}
        <Text style={styles.footer}>
          Your health information stays protected.
        </Text>
      </ScrollView>
    </SafeAreaView>
  );
}

// STYLES
const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: "#F5F7FF",
  },

  scrollContainer: {
    flexGrow: 1,
    justifyContent: "center",
    padding: 22,
  },

  header: {
    alignItems: "center",
    marginBottom: 28,
  },

  logo: {
    width: 65,
    height: 65,
    borderRadius: 20,
    backgroundColor: "#6256D9",
    alignItems: "center",
    justifyContent: "center",
    marginBottom: 12,
  },

  logoText: {
    color: "#FFFFFF",
    fontSize: 45,
    fontWeight: "bold",
  },

  appName: {
    fontSize: 27,
    fontWeight: "bold",
    color: "#25254A",
  },

  subtitle: {
    fontSize: 13,
    color: "#77778A",
    marginTop: 6,
  },

  card: {
    backgroundColor: "#FFFFFF",
    borderRadius: 22,
    padding: 23,
    elevation: 4,
  },

  title: {
    fontSize: 25,
    fontWeight: "bold",
    color: "#25254A",
  },

  description: {
    fontSize: 13,
    color: "#77778A",
    marginTop: 8,
    marginBottom: 25,
  },

  label: {
    fontSize: 14,
    fontWeight: "600",
    color: "#33334D",
    marginBottom: 9,
    marginTop: 13,
  },

  roleContainer: {
    flexDirection: "row",
    gap: 12,
  },

  roleButton: {
    flex: 1,
    padding: 13,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: "#DDDEEB",
    alignItems: "center",
  },

  activeRole: {
    backgroundColor: "#6256D9",
    borderColor: "#6256D9",
  },

  roleText: {
    color: "#55556A",
    fontWeight: "600",
  },

  activeRoleText: {
    color: "#FFFFFF",
  },

  input: {
    height: 50,
    borderWidth: 1,
    borderColor: "#DDDEEB",
    borderRadius: 10,
    paddingHorizontal: 14,
    fontSize: 14,
    color: "#25254A",
    backgroundColor: "#FFFFFF",
  },

  forgotButton: {
    alignSelf: "flex-end",
    marginTop: 12,
  },

  forgotText: {
    color: "#6256D9",
    fontSize: 13,
    fontWeight: "600",
  },

  loginButton: {
    backgroundColor: "#6256D9",
    padding: 16,
    borderRadius: 12,
    alignItems: "center",
    marginTop: 25,
  },

  disabledButton: {
    opacity: 0.6,
  },

  loginButtonText: {
    color: "#FFFFFF",
    fontSize: 16,
    fontWeight: "bold",
  },

  registerContainer: {
    flexDirection: "row",
    justifyContent: "center",
    marginTop: 22,
    flexWrap: "wrap",
  },

  registerText: {
    color: "#77778A",
    fontSize: 13,
  },

  registerLink: {
    color: "#6256D9",
    fontSize: 13,
    fontWeight: "bold",
  },

  pendingNote: {
    textAlign: "center",
    color: "#77778A",
    fontSize: 11,
    marginTop: 8,
    lineHeight: 16,
  },

  footer: {
    textAlign: "center",
    color: "#88889A",
    fontSize: 12,
    marginTop: 25,
  },
});
