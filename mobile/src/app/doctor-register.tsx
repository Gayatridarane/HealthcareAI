import { useRouter } from "expo-router";
import { useState } from "react";
import {
  ActivityIndicator,
  Alert,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import api from "../services/api";

export default function DoctorRegisterScreen() {
  const router = useRouter();

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [specialization, setSpecialization] = useState("");
  const [qualification, setQualification] = useState("");
  const [registrationNumber, setRegistrationNumber] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [loading, setLoading] = useState(false);

  const handleDoctorRegister = async () => {
    if (
      !fullName.trim() ||
      !email.trim() ||
      !phone.trim() ||
      !specialization.trim() ||
      !qualification.trim() ||
      !registrationNumber.trim() ||
      !password ||
      !confirmPassword
    ) {
      Alert.alert("Required", "Please fill in all fields.");
      return;
    }

    if (fullName.trim().length < 2) {
      Alert.alert("Invalid Name", "Full name must be at least 2 characters.");
      return;
    }

    if (!/^\S+@\S+\.\S+$/.test(email.trim())) {
      Alert.alert("Invalid Email", "Please enter a valid email address.");
      return;
    }

    if (!/^\d{10,15}$/.test(phone.trim())) {
      Alert.alert(
        "Invalid Phone",
        "Enter a valid phone number (10 to 15 digits)."
      );
      return;
    }

    if (registrationNumber.trim().length < 3) {
      Alert.alert(
        "Invalid Registration Number",
        "Enter a valid medical registration number."
      );
      return;
    }

    if (password.length < 8) {
      Alert.alert(
        "Weak Password",
        "Password must be at least 8 characters long."
      );
      return;
    }

    if (password !== confirmPassword) {
      Alert.alert("Password Error", "Passwords do not match.");
      return;
    }

    try {
      setLoading(true);

      const response = await api.post("/auth/register-doctor", {
        full_name: fullName.trim(),
        email: email.trim().toLowerCase(),
        phone: phone.trim(),
        specialization: specialization.trim(),
        qualification: qualification.trim(),
        medical_registration_number: registrationNumber.trim().toUpperCase(),
        password,
      });

      const status = response.data?.verification_status || "pending";

      Alert.alert(
        "Registration Submitted",
        `Thank you, ${response.data?.user?.full_name || fullName.trim()}.\n\n` +
          `Your doctor account status is "${status}". You will be able to log in once an authorized administrator approves your account.`,
        [
          {
            text: "Back to Login",
            onPress: () => router.replace("/"),
          },
        ]
      );
    } catch (error: any) {
      const detail = error.response?.data?.detail;
      let errorMessage = "Unable to register doctor account. Please try again.";

      if (typeof detail === "string") {
        errorMessage = detail;
      } else if (Array.isArray(detail)) {
        errorMessage = detail.map((item: any) => item.msg).join("\n");
      } else if (error.code === "ECONNABORTED") {
        errorMessage = "Request timed out. Please try again.";
      } else if (!error.response) {
        errorMessage =
          "Cannot connect to the server. Please check your internet connection.";
      }

      Alert.alert("Registration Failed", errorMessage);
    } finally {
      setLoading(false);
    }
  };

  return (
    <SafeAreaView style={styles.container}>
      <ScrollView
        contentContainerStyle={styles.content}
        keyboardShouldPersistTaps="handled"
      >
        <TouchableOpacity onPress={() => router.back()}>
          <Text style={styles.back}>← Back to Login</Text>
        </TouchableOpacity>

        <Text style={styles.heading}>Doctor Registration</Text>
        <Text style={styles.subtitle}>
          Submit your credentials to request a verified doctor account.
        </Text>

        <View style={styles.noticeCard}>
          <Text style={styles.noticeTitle}>Verification Required</Text>
          <Text style={styles.noticeText}>
            Doctor accounts remain pending verification until approved by an
            authorized administrator. Access to patient records requires both
            approval and explicit patient consent.
          </Text>
        </View>

        <Text style={styles.label}>Full Name</Text>
        <TextInput
          style={styles.input}
          placeholder="Dr. Full Name"
          placeholderTextColor="#999"
          value={fullName}
          onChangeText={setFullName}
        />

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

        <Text style={styles.label}>Phone Number</Text>
        <TextInput
          style={styles.input}
          placeholder="Enter 10-digit phone number"
          placeholderTextColor="#999"
          keyboardType="phone-pad"
          maxLength={15}
          value={phone}
          onChangeText={setPhone}
        />

        <Text style={styles.label}>Medical Specialization</Text>
        <TextInput
          style={styles.input}
          placeholder="e.g. Cardiology, General Medicine"
          placeholderTextColor="#999"
          value={specialization}
          onChangeText={setSpecialization}
        />

        <Text style={styles.label}>Qualification</Text>
        <TextInput
          style={styles.input}
          placeholder="e.g. MBBS, MD"
          placeholderTextColor="#999"
          value={qualification}
          onChangeText={setQualification}
        />

        <Text style={styles.label}>Medical Registration Number</Text>
        <TextInput
          style={styles.input}
          placeholder="Enter official registration ID"
          placeholderTextColor="#999"
          autoCapitalize="characters"
          autoCorrect={false}
          value={registrationNumber}
          onChangeText={setRegistrationNumber}
        />

        <Text style={styles.label}>Password</Text>
        <TextInput
          style={styles.input}
          placeholder="Minimum 8 characters"
          placeholderTextColor="#999"
          secureTextEntry
          value={password}
          onChangeText={setPassword}
        />

        <Text style={styles.label}>Confirm Password</Text>
        <TextInput
          style={styles.input}
          placeholder="Confirm your password"
          placeholderTextColor="#999"
          secureTextEntry
          value={confirmPassword}
          onChangeText={setConfirmPassword}
        />

        <TouchableOpacity
          style={[styles.registerButton, loading && styles.disabledButton]}
          onPress={handleDoctorRegister}
          disabled={loading}
        >
          {loading ? (
            <ActivityIndicator color="#FFFFFF" />
          ) : (
            <Text style={styles.registerButtonText}>Register</Text>
          )}
        </TouchableOpacity>

        <View style={styles.loginRow}>
          <Text style={styles.loginText}>Are you a patient? </Text>
          <TouchableOpacity onPress={() => router.replace("/register")}>
            <Text style={styles.loginLink}>Register as Patient</Text>
          </TouchableOpacity>
        </View>

        <View style={styles.loginRow}>
          <Text style={styles.loginText}>Already have an account? </Text>
          <TouchableOpacity onPress={() => router.back()}>
            <Text style={styles.loginLink}>Login</Text>
          </TouchableOpacity>
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: "#F5F7FF",
  },
  content: {
    padding: 22,
    paddingBottom: 40,
  },
  back: {
    color: "#6256D9",
    fontSize: 15,
    fontWeight: "600",
    marginBottom: 22,
  },
  heading: {
    fontSize: 28,
    fontWeight: "bold",
    color: "#25254A",
  },
  subtitle: {
    color: "#77778A",
    marginTop: 8,
    marginBottom: 18,
    fontSize: 14,
  },
  noticeCard: {
    backgroundColor: "#EDEBFF",
    borderRadius: 12,
    padding: 14,
    marginBottom: 10,
    borderWidth: 1,
    borderColor: "#D8D2FA",
  },
  noticeTitle: {
    color: "#393078",
    fontWeight: "bold",
    fontSize: 13,
    marginBottom: 4,
  },
  noticeText: {
    color: "#524988",
    fontSize: 12,
    lineHeight: 18,
  },
  label: {
    color: "#33334D",
    fontWeight: "600",
    marginTop: 15,
    marginBottom: 8,
  },
  input: {
    height: 50,
    backgroundColor: "#FFFFFF",
    borderWidth: 1,
    borderColor: "#DDDEEB",
    borderRadius: 10,
    paddingHorizontal: 14,
    color: "#25254A",
  },
  registerButton: {
    backgroundColor: "#6256D9",
    padding: 16,
    borderRadius: 12,
    alignItems: "center",
    marginTop: 28,
  },
  disabledButton: {
    opacity: 0.6,
  },
  registerButtonText: {
    color: "#FFFFFF",
    fontWeight: "bold",
    fontSize: 16,
  },
  loginRow: {
    flexDirection: "row",
    justifyContent: "center",
    marginTop: 18,
    flexWrap: "wrap",
  },
  loginText: {
    color: "#77778A",
  },
  loginLink: {
    color: "#6256D9",
    fontWeight: "bold",
  },
});
