USE smart_survey;

-- =========================================================
-- BASIC ELIGIBILITY + WEIGHTED FEEDBACK SETUP
-- =========================================================
-- Eligibility rules:
-- 1. attendance_percentage >= 60
-- 2. quiz_count >= 1
-- 3. disciplinary_record = 0
-- 4. malpractice_case = 0
--
-- Weight rules:
-- 1.0 -> attendance >= 85 AND quiz_average >= 75
-- 0.7 -> attendance >= 70 AND quiz_average >= 50
-- 0.4 -> eligible, but lower participation
-- 0.0 -> not eligible

CREATE TABLE IF NOT EXISTS student_feedback_profile (
    profile_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL UNIQUE,
    roll_no VARCHAR(20) NOT NULL UNIQUE,
    student_name VARCHAR(100) NOT NULL,
    attendance_percentage FLOAT DEFAULT 0,
    quiz_count INT DEFAULT 0,
    quiz_average FLOAT DEFAULT 0,
    disciplinary_record BOOLEAN DEFAULT FALSE,
    malpractice_case BOOLEAN DEFAULT FALSE,
    feedback_weight FLOAT DEFAULT 0,
    is_eligible BOOLEAN DEFAULT FALSE,
    updated_on TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES USERS(user_id)
);

INSERT IGNORE INTO USERS(username, password, role) VALUES
('student01', '123', 'student'),
('student02', '123', 'student'),
('student03', '123', 'student'),
('student04', '123', 'student'),
('student05', '123', 'student'),
('student06', '123', 'student'),
('student07', '123', 'student'),
('student08', '123', 'student'),
('student09', '123', 'student'),
('student10', '123', 'student'),
('student11', '123', 'student'),
('student12', '123', 'student'),
('student13', '123', 'student'),
('student14', '123', 'student'),
('student15', '123', 'student'),
('student16', '123', 'student'),
('student17', '123', 'student'),
('student18', '123', 'student'),
('student19', '123', 'student'),
('student20', '123', 'student'),
('student21', '123', 'student'),
('student22', '123', 'student'),
('student23', '123', 'student'),
('student24', '123', 'student'),
('student25', '123', 'student'),
('student26', '123', 'student'),
('student27', '123', 'student'),
('student28', '123', 'student'),
('student29', '123', 'student'),
('student30', '123', 'student');

INSERT IGNORE INTO student_feedback_profile
(user_id, roll_no, student_name, attendance_percentage, quiz_count, quiz_average, disciplinary_record, malpractice_case, feedback_weight, is_eligible)
SELECT user_id, '24CS001', 'Aarav Sharma', 66, 3, 25, 8, 9, 1.0, 1 FROM USERS WHERE username='student01';
INSERT IGNORE INTO student_feedback_profile
(user_id, roll_no, student_name, attendance_percentage, quiz_count, quiz_average, disciplinary_record, malpractice_case, feedback_weight, is_eligible)
SELECT user_id, '24CS002', 'Vivaan Patel', 88, 2, 76, 0, 0, 1.0, 1 FROM USERS WHERE username='student02';
INSERT IGNORE INTO student_feedback_profile
(user_id, roll_no, student_name, attendance_percentage, quiz_count, quiz_average, disciplinary_record, malpractice_case, feedback_weight, is_eligible)
SELECT user_id, '24CS003', 'Aditya Verma', 84, 2, 72, 0, 0, 0.7, 1 FROM USERS WHERE username='student03';
INSERT IGNORE INTO student_feedback_profile
(user_id, roll_no, student_name, attendance_percentage, quiz_count, quiz_average, disciplinary_record, malpractice_case, feedback_weight, is_eligible)
SELECT user_id, '24CS004', 'Krishna Iyer', 90, 3, 79, 0, 0, 1.0, 1 FROM USERS WHERE username='student04';
INSERT IGNORE INTO student_feedback_profile
(user_id, roll_no, student_name, attendance_percentage, quiz_count, quiz_average, disciplinary_record, malpractice_case, feedback_weight, is_eligible)
SELECT user_id, '24CS005', 'Rohan Nair', 76, 2, 64, 0, 0, 0.7, 1 FROM USERS WHERE username='student05';
INSERT IGNORE INTO student_feedback_profile
(user_id, roll_no, student_name, attendance_percentage, quiz_count, quiz_average, disciplinary_record, malpractice_case, feedback_weight, is_eligible)
SELECT user_id, '24CS006', 'Sanjana Reddy', 69, 2, 58, 0, 0, 0.4, 1 FROM USERS WHERE username='student06';
INSERT IGNORE INTO student_feedback_profile
(user_id, roll_no, student_name, attendance_percentage, quiz_count, quiz_average, disciplinary_record, malpractice_case, feedback_weight, is_eligible)
SELECT user_id, '24CS007', 'Meera Joshi', 95, 4, 88, 0, 0, 1.0, 1 FROM USERS WHERE username='student07';
INSERT IGNORE INTO student_feedback_profile
(user_id, roll_no, student_name, attendance_percentage, quiz_count, quiz_average, disciplinary_record, malpractice_case, feedback_weight, is_eligible)
SELECT user_id, '24CS008', 'Arjun Menon', 82, 2, 68, 15, 10, 0.7, 1 FROM USERS WHERE username='student08';
INSERT IGNORE INTO student_feedback_profile
(user_id, roll_no, student_name, attendance_percentage, quiz_count, quiz_average, disciplinary_record, malpractice_case, feedback_weight, is_eligible)
SELECT user_id, '24CS009', 'Diya Kapoor', 74, 1, 54, 0, 0, 0.7, 1 FROM USERS WHERE username='student09';
INSERT IGNORE INTO student_feedback_profile
(user_id, roll_no, student_name, attendance_percentage, quiz_count, quiz_average, disciplinary_record, malpractice_case, feedback_weight, is_eligible)
SELECT user_id, '24CS010', 'Ishaan Singh', 66, 1, 48, 0, 0, 0.4, 1 FROM USERS WHERE username='student10';
INSERT IGNORE INTO student_feedback_profile
(user_id, roll_no, student_name, attendance_percentage, quiz_count, quiz_average, disciplinary_record, malpractice_case, feedback_weight, is_eligible)
SELECT user_id, '24CS011', 'Ananya Gupta', 91, 3, 82, 0, 0, 1.0, 1 FROM USERS WHERE username='student11';
INSERT IGNORE INTO student_feedback_profile
(user_id, roll_no, student_name, attendance_percentage, quiz_count, quiz_average, disciplinary_record, malpractice_case, feedback_weight, is_eligible)
SELECT user_id, '24CS012', 'Rahul Deshmukh', 78, 2, 61, 0, 0, 0.7, 1 FROM USERS WHERE username='student12';
INSERT IGNORE INTO student_feedback_profile
(user_id, roll_no, student_name, attendance_percentage, quiz_count, quiz_average, disciplinary_record, malpractice_case, feedback_weight, is_eligible)
SELECT user_id, '24CS013', 'Priya Kulkarni', 87, 3, 77, 0, 0, 1.0, 1 FROM USERS WHERE username='student13';
INSERT IGNORE INTO student_feedback_profile
(user_id, roll_no, student_name, attendance_percentage, quiz_count, quiz_average, disciplinary_record, malpractice_case, feedback_weight, is_eligible)
SELECT user_id, '24CS014', 'Karthik Rajan', 73, 1, 52, 0, 0, 0.7, 1 FROM USERS WHERE username='student14';
INSERT IGNORE INTO student_feedback_profile
(user_id, roll_no, student_name, attendance_percentage, quiz_count, quiz_average, disciplinary_record, malpractice_case, feedback_weight, is_eligible)
SELECT user_id, '24CS015', 'Sneha Pillai', 64, 1, 45, 0, 0, 0.4, 1 FROM USERS WHERE username='student15';
INSERT IGNORE INTO student_feedback_profile
(user_id, roll_no, student_name, attendance_percentage, quiz_count, quiz_average, disciplinary_record, malpractice_case, feedback_weight, is_eligible)
SELECT user_id, '24CS016', 'Harsh Vardhan', 59, 2, 51, 0, 0, 0.0, 0 FROM USERS WHERE username='student16';
INSERT IGNORE INTO student_feedback_profile
(user_id, roll_no, student_name, attendance_percentage, quiz_count, quiz_average, disciplinary_record, malpractice_case, feedback_weight, is_eligible)
SELECT user_id, '24CS017', 'Lavanya Rao', 71, 2, 56, 0, 0, 0.7, 1 FROM USERS WHERE username='student17';
INSERT IGNORE INTO student_feedback_profile
(user_id, roll_no, student_name, attendance_percentage, quiz_count, quiz_average, disciplinary_record, malpractice_case, feedback_weight, is_eligible)
SELECT user_id, '24CS018', 'Nikhil Bhat', 86, 3, 80, 0, 0, 1.0, 1 FROM USERS WHERE username='student18';
INSERT IGNORE INTO student_feedback_profile
(user_id, roll_no, student_name, attendance_percentage, quiz_count, quiz_average, disciplinary_record, malpractice_case, feedback_weight, is_eligible)
SELECT user_id, '24CS019', 'Pooja Yadav', 68, 1, 47, 0, 0, 0.4, 1 FROM USERS WHERE username='student19';
INSERT IGNORE INTO student_feedback_profile
(user_id, roll_no, student_name, attendance_percentage, quiz_count, quiz_average, disciplinary_record, malpractice_case, feedback_weight, is_eligible)
SELECT user_id, '24CS020', 'Manav Chawla', 93, 4, 85, 0, 0, 1.0, 1 FROM USERS WHERE username='student20';
INSERT IGNORE INTO student_feedback_profile
(user_id, roll_no, student_name, attendance_percentage, quiz_count, quiz_average, disciplinary_record, malpractice_case, feedback_weight, is_eligible)
SELECT user_id, '24CS021', 'Neha Saxena', 72, 0, 0, 0, 0, 0.0, 0 FROM USERS WHERE username='student21';
INSERT IGNORE INTO student_feedback_profile
(user_id, roll_no, student_name, attendance_percentage, quiz_count, quiz_average, disciplinary_record, malpractice_case, feedback_weight, is_eligible)
SELECT user_id, '24CS022', 'Siddharth Jain', 81, 2, 69, 1, 0, 0.0, 0 FROM USERS WHERE username='student22';
INSERT IGNORE INTO student_feedback_profile
(user_id, roll_no, student_name, attendance_percentage, quiz_count, quiz_average, disciplinary_record, malpractice_case, feedback_weight, is_eligible)
SELECT user_id, '24CS023', 'Kavya Mishra', 85, 3, 74, 0, 0, 0.7, 1 FROM USERS WHERE username='student23';
INSERT IGNORE INTO student_feedback_profile
(user_id, roll_no, student_name, attendance_percentage, quiz_count, quiz_average, disciplinary_record, malpractice_case, feedback_weight, is_eligible)
SELECT user_id, '24CS024', 'Yash Agarwal', 62, 1, 43, 0, 0, 0.4, 1 FROM USERS WHERE username='student24';
INSERT IGNORE INTO student_feedback_profile
(user_id, roll_no, student_name, attendance_percentage, quiz_count, quiz_average, disciplinary_record, malpractice_case, feedback_weight, is_eligible)
SELECT user_id, '24CS025', 'Tanvi Shetty', 79, 2, 63, 0, 0, 0.7, 1 FROM USERS WHERE username='student25';
INSERT IGNORE INTO student_feedback_profile
(user_id, roll_no, student_name, attendance_percentage, quiz_count, quiz_average, disciplinary_record, malpractice_case, feedback_weight, is_eligible)
SELECT user_id, '24CS026', 'Dev Malhotra', 88, 3, 78, 0, 1, 0.0, 0 FROM USERS WHERE username='student26';
INSERT IGNORE INTO student_feedback_profile
(user_id, roll_no, student_name, attendance_percentage, quiz_count, quiz_average, disciplinary_record, malpractice_case, feedback_weight, is_eligible)
SELECT user_id, '24CS027', 'Ritika Bose', 67, 1, 49, 0, 0, 0.4, 1 FROM USERS WHERE username='student27';
INSERT IGNORE INTO student_feedback_profile
(user_id, roll_no, student_name, attendance_percentage, quiz_count, quiz_average, disciplinary_record, malpractice_case, feedback_weight, is_eligible)
SELECT user_id, '24CS028', 'Akash Tripathi', 90, 3, 83, 0, 0, 1.0, 1 FROM USERS WHERE username='student28';
INSERT IGNORE INTO student_feedback_profile
(user_id, roll_no, student_name, attendance_percentage, quiz_count, quiz_average, disciplinary_record, malpractice_case, feedback_weight, is_eligible)
SELECT user_id, '24CS029', 'Ira Mukherjee', 75, 2, 57, 0, 0, 0.7, 1 FROM USERS WHERE username='student29';
INSERT IGNORE INTO student_feedback_profile
(user_id, roll_no, student_name, attendance_percentage, quiz_count, quiz_average, disciplinary_record, malpractice_case, feedback_weight, is_eligible)
SELECT user_id, '24CS030', 'Varun Sethi', 58, 0, 0, 0, 0, 0.0, 0 FROM USERS WHERE username='student30';

-- Helpful check query
SELECT roll_no, student_name, attendance_percentage, quiz_count, quiz_average,
       disciplinary_record, malpractice_case, feedback_weight, is_eligible
FROM student_feedback_profile
ORDER BY roll_no;
