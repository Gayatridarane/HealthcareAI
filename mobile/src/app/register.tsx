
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

export default function RegisterScreen() {
  const router = useRouter();

  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [dob, setDob] = useState("");
  const [gender, setGender] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [loading, setLoading] = useState(false);

  const handleRegister = async () => {
    if (
      !name.trim() ||
      !email.trim() ||
      !phone.trim() ||
      !dob.trim() ||
      !gender ||
      !password ||
      !confirmPassword
    ) {
      Alert.alert("Required", "Please fill in all fields.");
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

    if (!/^\S+@\S+\.\S+$/.test(email.trim())) {
      Alert.alert("Invalid Email", "Please enter a valid email.");
      return;
    }

    if (!/^\d{10}$/.test(phone)) {
      Alert.alert("Invalid Phone", "Enter a 10-digit mobile number.");
      return;
    }

    // Convert DD/MM/YYYY into YYYY-MM-DD
    const dobParts = dob.split("/");

    if (
      dobParts.length !== 3 ||
      !/^\d{2}$/.test(dobParts[0]) ||
      !/^\d{2}$/.test(dobParts[1]) ||
      !/^\d{4}$/.test(dobParts[2])
    ) {
      Alert.alert("Invalid Date", "Enter date in DD/MM/YYYY format.");
      return;
    }

    const [day, month, year] = dobParts;
    const dateOfBirth = `${year}-${month}-${day}`;

    const parsedDate = new Date(`${dateOfBirth}T00:00:00`);

    if (
      Number.isNaN(parsedDate.getTime()) ||
      parsedDate.getFullYear() !== Number(year) ||
      parsedDate.getMonth() + 1 !== Number(month) ||
      parsedDate.getDate() !== Number(day) ||
      parsedDate >= new Date(new Date().toDateString())
    ) {
      Alert.alert("Invalid Date", "Please enter a valid past date.");
      return;
    }

    try {
      setLoading(true);

      const response = await api.post("/auth/register", {
        full_name: name.trim(),
        email: email.trim().toLowerCase(),
        phone: phone.trim(),
        date_of_birth: dateOfBirth,
        gender,
        password,
      });

      Alert.alert(
        "Registration Successful",
        `Welcome, ${response.data.full_name}! Your account has been created.`,
        [
          {
            text: "OK",
            onPress: () => router.back(),
          },
        ]
      );
    } catch (error: any) {
      const message =
        error.response?.data?.detail;

      let errorMessage = "Unable to register. Please try again.";

      if (typeof message === "string") {
        errorMessage = message;
      } else if (Array.isArray(message)) {
        errorMessage = message
          .map((item: any) => item.msg)
          .join("\n");
      } else if (error.code === "ECONNABORTED") {
        errorMessage = "Request timed out. Please try again.";
      } else if (!error.response) {
        errorMessage =
          "Cannot connect to the server. Check that your backend is running.";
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

        <Text style={styles.heading}>Create Account</Text>
        <Text style={styles.subtitle}>
          Register to manage your medical history securely.
        </Text>

        <Text style={styles.label}>Full Name</Text>
        <TextInput
          style={styles.input}
          placeholder="Enter your full name"
          value={name}
          onChangeText={setName}
        />

        <Text style={styles.label}>Email Address</Text>
        <TextInput
          style={styles.input}
          placeholder="Enter your email"
          keyboardType="email-address"
          autoCapitalize="none"
          value={email}
          onChangeText={setEmail}
        />

        <Text style={styles.label}>Mobile Number</Text>
        <TextInput
          style={styles.input}
          placeholder="Enter 10-digit mobile number"
          keyboardType="phone-pad"
          maxLength={10}
          value={phone}
          onChangeText={setPhone}
        />

        <Text style={styles.label}>Date of Birth</Text>
        <TextInput
          style={styles.input}
          placeholder="DD/MM/YYYY"
          value={dob}
          onChangeText={setDob}
        />

        <Text style={styles.label}>Gender</Text>
        <View style={styles.genderRow}>
          {["Male", "Female", "Other"].map((item) => (
            <TouchableOpacity
              key={item}
              style={[
                styles.genderButton,
                gender === item && styles.selectedGender,
              ]}
              onPress={() => setGender(item)}
            >
              <Text
                style={[
                  styles.genderText,
                  gender === item && styles.selectedGenderText,
                ]}
              >
                {item}
              </Text>
            </TouchableOpacity>
          ))}
        </View>

        <Text style={styles.label}>Password</Text>
        <TextInput
          style={styles.input}
          placeholder="Create password"
          secureTextEntry
          value={password}
          onChangeText={setPassword}
        />

        <Text style={styles.label}>Confirm Password</Text>
        <TextInput
          style={styles.input}
          placeholder="Confirm your password"
          secureTextEntry
          value={confirmPassword}
          onChangeText={setConfirmPassword}
        />

        <TouchableOpacity
          style={[styles.registerButton, loading && styles.disabledButton]}
          onPress={handleRegister}
          disabled={loading}
        >
          {loading ? (
            <ActivityIndicator color="#FFFFFF" />
          ) : (
            <Text style={styles.registerButtonText}>
              Register
            </Text>
          )}
        </TouchableOpacity>

        <View style={styles.loginRow}>
          <Text style={styles.loginText}>
            Are you a doctor?{" "}
          </Text>
          <TouchableOpacity onPress={() => router.replace("/doctor-register")}>
            <Text style={styles.loginLink}>Register as Doctor</Text>
          </TouchableOpacity>
        </View>

        <View style={styles.loginRow}>
          <Text style={styles.loginText}>
            Already have an account?{" "}
          </Text>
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
    marginBottom: 25,
  },
  heading: {
    fontSize: 28,
    fontWeight: "bold",
    color: "#25254A",
  },
  subtitle: {
    color: "#77778A",
    marginTop: 8,
    marginBottom: 20,
    fontSize: 14,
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
  genderRow: {
    flexDirection: "row",
    gap: 8,
  },
  genderButton: {
    flex: 1,
    padding: 13,
    alignItems: "center",
    borderWidth: 1,
    borderColor: "#DDDEEB",
    borderRadius: 10,
    backgroundColor: "#FFFFFF",
  },
  selectedGender: {
    backgroundColor: "#6256D9",
    borderColor: "#6256D9",
  },
  genderText: {
    color: "#55556A",
  },
  selectedGenderText: {
    color: "#FFFFFF",
    fontWeight: "bold",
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
    marginTop: 22,
  },
  loginText: {
    color: "#77778A",
  },
  loginLink: {
    color: "#6256D9",
    fontWeight: "bold",
  },
});
