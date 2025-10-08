import streamlit as st
import pandas as pd
from google import genai
from google.genai.errors import APIError

# --- Cấu hình Trang Streamlit ---
st.set_page_config(
    page_title="App Phân Tích Báo Cáo Tài Chính",
    layout="wide"
)

st.title("Ứng dụng Phân Tích Báo Cáo Tài Chính 📊")

# --- Hàm tính toán chính (Sử dụng Caching để Tối ưu hiệu suất)
@st.cache_data
def process_financial_data(df):
    """Thực hiện các phép tính Tăng trưởng và Tỷ trọng."""
    
    # Đảm bảo các giá trị là số để tính toán
    numeric_cols = ['Năm trước', 'Năm sau']
    for col in numeric_cols:
        df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0)
    
    # 1. Tính Tốc độ Tăng trưởng
    # Dùng .replace(0, 1e-9) cho Series Pandas để tránh lỗi chia cho 0
    df['Tốc độ tăng trưởng (%)'] = (
        (df['Năm sau'] - df['Năm trước']) / df['Năm trước'].replace(0, 1e-9)
    ) * 100

    # 2. Tính Tỷ trọng theo Tổng Tài sản
    # Lọc chỉ tiêu "TỔNG CỘNG TÀI SẢN"
    tong_tai_san_row = df[df['Chỉ tiêu'].str.contains('TỔNG CỘNG TÀI SẢN', case=False, na=False)]
    
    if tong_tai_san_row.empty:
        raise ValueError("Không tìm thấy chỉ tiêu 'TỔNG CỘNG TÀI SẢN'.")

    tong_tai_san_N_1 = tong_tai_san_row['Năm trước'].iloc[0]
    tong_tai_san_N = tong_tai_san_row['Năm sau'].iloc[0]

    # Xử lý giá trị 0 thủ công cho mẫu số để tính tỷ trọng
    divisor_N_1 = tong_tai_san_N_1 if tong_tai_san_N_1 != 0 else 1e-9
    divisor_N = tong_tai_san_N if tong_tai_san_N != 0 else 1e-9

    # Tính tỷ trọng với mẫu số đã được xử lý
    df['Tỷ trọng Năm trước (%)'] = (df['Năm trước'] / divisor_N_1) * 100
    df['Tỷ trọng Năm sau (%)'] = (df['Năm sau'] / divisor_N) * 100
    
    return df

# --- Hàm gọi API Gemini (Dùng cho Phân tích Tổng quan 1 lần) ---
def get_ai_analysis(data_for_ai, api_key):
    """Gửi dữ liệu phân tích đến Gemini API và nhận nhận xét."""
    try:
        client = genai.Client(api_key=api_key)
        model_name = 'gemini-2.5-flash' 

        prompt = f"""
        Bạn là một chuyên gia phân tích tài chính chuyên nghiệp. Dựa trên các chỉ số tài chính
        sau, hãy đưa ra một nhận xét khách quan, ngắn gọn (khoảng 3-4 đoạn) về tình
        hình tài chính của doanh nghiệp. Đánh giá tập trung vào tốc độ tăng trưởng,
        thay đổi cơ cấu tài sản và khả năng thanh toán hiện hành.
        
        Dữ liệu thô và chỉ số:
        {data_for_ai}
        """

        response = client.models.generate_content(
            model=model_name,
            contents=prompt
        )
        return response.text

    except APIError as e:
        return f"Lỗi gọi Gemini API: Vui lòng kiểm tra Khóa API hoặc giới hạn sử dụng. Chi tiết lỗi: {e}"
    except KeyError:
        return "Lỗi: Không tìm thấy Khóa API 'GEMINI_API_KEY'. Vui lòng kiểm tra cấu hình Secrets trên Streamlit Cloud."
    except Exception as e:
        return f"Đã xảy ra lỗi không xác định: {e}"

# --- Khởi tạo Session State cho Chat ---
if "messages" not in st.session_state:
    st.session_state.messages = []
if "df_processed" not in st.session_state:
    st.session_state.df_processed = None
if "chat_session" not in st.session_state:
    st.session_state.chat_session = None


# --- Chức năng 1: Tải File ---
uploaded_file = st.file_uploader(
    "1. Tải file Excel Báo cáo Tài chính (Chỉ tiêu | Năm trước | Năm sau)",
    type=['xlsx', 'xls']
)

if uploaded_file is not None:
    try:
        df_raw = pd.read_excel(uploaded_file)
        
        # Tiền xử lý: Đảm bảo chỉ có 3 cột quan trọng
        df_raw.columns = ['Chỉ tiêu', 'Năm trước', 'Năm sau']
        
        # Xử lý dữ liệu
        df_processed = process_financial_data(df_raw.copy())
        
        # *********** LƯU DỮ LIỆU VÀO SESSION STATE CHO CHAT ***********
        st.session_state.df_processed = df_processed
        # *************************************************************

        if df_processed is not None:
            
            # --- Chức năng 2 & 3: Hiển thị Kết quả ---
            st.subheader("2. Tốc độ Tăng trưởng & 3. Tỷ trọng Cơ cấu Tài sản")
            st.dataframe(df_processed.style.format({
                'Năm trước': '{:,.0f}',
                'Năm sau': '{:,.0f}',
                'Tốc độ tăng trưởng (%)': '{:.2f}%',
                'Tỷ trọng Năm trước (%)': '{:.2f}%',
                'Tỷ trọng Năm sau (%)': '{:.2f}%'
            }), use_container_width=True)
            
            # --- Chức năng 4: Tính Chỉ số Tài chính ---
            st.subheader("4. Các Chỉ số Tài chính Cơ bản")
            
            # Khởi tạo giá trị mặc định cho chỉ số thanh toán
            thanh_toan_hien_hanh_N = "N/A"
            thanh_toan_hien_hanh_N_1 = "N/A"
            
            try:
                # Lọc giá trị cho Chỉ số Thanh toán Hiện hành
                
                # Lấy Tài sản ngắn hạn
                tsnh_n = df_processed[df_processed['Chỉ tiêu'].str.contains('TÀI SẢN NGẮN HẠN', case=False, na=False)]['Năm sau'].iloc[0]
                tsnh_n_1 = df_processed[df_processed['Chỉ tiêu'].str.contains('TÀI SẢN NGẮN HẠN', case=False, na=False)]['Năm trước'].iloc[0]

                # Lấy Nợ ngắn hạn
                no_ngan_han_N = df_processed[df_processed['Chỉ tiêu'].str.contains('NỢ NGẮN HẠN', case=False, na=False)]['Năm sau'].iloc[0]  
                no_ngan_han_N_1 = df_processed[df_processed['Chỉ tiêu'].str.contains('NỢ NGẮN HẠN', case=False, na=False)]['Năm trước'].iloc[0]

                # Tính toán, tránh chia cho 0
                if no_ngan_han_N != 0:
                    thanh_toan_hien_hanh_N = tsnh_n / no_ngan_han_N
                if no_ngan_han_N_1 != 0:
                    thanh_toan_hien_hanh_N_1 = tsnh_n_1 / no_ngan_han_N_1

                col1, col2 = st.columns(2)
                with col1:
                    st.metric(
                        label="Chỉ số Thanh toán Hiện hành (Năm trước)",
                        value=f"{thanh_toan_hien_hanh_N:.2f} lần" if isinstance(thanh_toan_hien_hanh_N, float) else "N/A"
                    )
                with col2:
                    if isinstance(thanh_toan_hien_hanh_N, float) and isinstance(thanh_toan_hien_hanh_N_1, float):
                        delta_value = thanh_toan_hien_hanh_N - thanh_toan_hien_hanh_N_1
                    else:
                        delta_value = None

                    st.metric(
                        label="Chỉ số Thanh toán Hiện hành (Năm sau)",
                        value=f"{thanh_toan_hien_hanh_N:.2f} lần" if isinstance(thanh_toan_hien_hanh_N, float) else "N/A",
                        delta=f"{delta_value:.2f}" if delta_value is not None else None
                    )
                    
            except IndexError:
                st.warning("Thiếu chỉ tiêu 'TÀI SẢN NGẮN HẠN' hoặc 'NỢ NGẮN HẠN' để tính chỉ số.")
                thanh_toan_hien_hanh_N = "N/A" 
                thanh_toan_hien_hanh_N_1 = "N/A"
            
            # --- Chức năng 5: Nhận xét AI (Phân tích Tổng quan 1 lần) ---
            st.subheader("5. Nhận xét Tình hình Tài chính (AI Tổng quan)")
            
            # Chuẩn bị dữ liệu để gửi cho AI
            data_for_ai = pd.DataFrame({
                'Chỉ tiêu': [
                    'Toàn bộ Bảng phân tích (dữ liệu thô)', 
                    'Tăng trưởng Tài sản ngắn hạn (%)', 
                    'Thanh toán hiện hành (N-1)', 
                    'Thanh toán hiện hành (N)'
                ],
                'Giá trị': [
                    df_processed.to_markdown(index=False),
                    f"{df_processed[df_processed['Chỉ tiêu'].str.contains('TÀI SẢN NGẮN HẠN', case=False, na=False)]['Tốc độ tăng trưởng (%)'].iloc[0]:.2f}%" if not df_processed[df_processed['Chỉ tiêu'].str.contains('TÀI SẢN NGẮN HẠN', case=False, na=False)].empty else "N/A",
                    f"{thanh_toan_hien_hanh_N_1:.2f}" if isinstance(thanh_toan_hien_hanh_N_1, float) else "N/A", 
                    f"{thanh_toan_hien_hanh_N:.2f}" if isinstance(thanh_toan_hien_hanh_N, float) else "N/A"
                ]
            }).to_markdown(index=False) 

            if st.button("Yêu cầu AI Phân tích Tổng quan"):
                api_key = st.secrets.get("GEMINI_API_KEY") 
                
                if api_key:
                    with st.spinner('Đang gửi dữ liệu và chờ Gemini phân tích...'):
                        ai_result = get_ai_analysis(data_for_ai, api_key)
                        st.markdown("**Kết quả Phân tích từ Gemini AI:**")
                        st.info(ai_result)
                else:
                    st.error("Lỗi: Không tìm thấy Khóa API. Vui lòng cấu hình Khóa 'GEMINI_API_KEY' trong Streamlit Secrets.")

            
            # ----------------------------------------------------------------------------------
            # *********** CHỨC NĂNG MỚI: KHUNG CHAT HỎI ĐÁP TRỰC TIẾP ***********
            # ----------------------------------------------------------------------------------

            st.markdown("---")
            st.subheader("6. Khung Chat Hỏi đáp Trực tiếp với Gemini")
            st.caption("Sử dụng khung chat này để hỏi các câu hỏi chuyên sâu và có tính hội thoại dựa trên dữ liệu Báo cáo Tài chính đã tải lên.")
            
            # --- Lấy API Key và Khởi tạo Client ---
            api_key = st.secrets.get("GEMINI_API_KEY")
            
            if not api_key:
                st.error("Lỗi: Không tìm thấy Khóa API. Vui lòng cấu hình Khóa 'GEMINI_API_KEY' để sử dụng tính năng Chat.")
            else:
                try:
                    client = genai.Client(api_key=api_key)
                    
                    # --- Khởi tạo Chat Session (chỉ chạy 1 lần) ---
                    if st.session_state.chat_session is None:
                        
                        # Sử dụng df_processed từ session state
                        df_to_markdown = st.session_state.df_processed.to_markdown(index=False)
                        
                        system_instruction = f"""
                        Bạn là một chuyên gia phân tích tài chính AI, có khả năng phân tích chuyên sâu dữ liệu báo cáo tài chính.
                        Mọi câu trả lời của bạn phải dựa trên dữ liệu Báo cáo Tài chính đã được phân tích sau đây:
                        
                        Dữ liệu Báo cáo Tài chính:
                        {df_to_markdown}

                        Hãy trả lời các câu hỏi của người dùng một cách chính xác, chuyên nghiệp và duy trì tính chuyên môn cao trong suốt cuộc trò chuyện.
                        Nếu người dùng hỏi một câu hỏi không liên quan đến tài chính hoặc dữ liệu đã cung cấp, hãy lịch sự từ chối và đề nghị họ hỏi về báo cáo tài chính.
                        """
                        
                        # Bắt đầu phiên trò chuyện mới với System Instruction
                        st.session_state.chat_session = client.chats.create(
                            model='gemini-2.5-flash',
                            config={"system_instruction": system_instruction}
                        )
                        
                        # Thêm tin nhắn chào mừng (của AI) vào lịch sử, chỉ khi chat mới được khởi tạo
                        if not st.session_state.messages:
                            st.session_state.messages.append({"role": "assistant", "content": "Xin chào! Tôi là trợ lý phân tích tài chính AI. Dữ liệu của bạn đã sẵn sàng để phân tích sâu. Bạn muốn tôi phân tích chi tiết hơn về chỉ tiêu, tốc độ tăng trưởng hay tỷ trọng nào?"})

                    # --- Hiển thị lịch sử chat ---
                    for message in st.session_state.messages:
                        with st.chat_message(message["role"]):
                            st.markdown(message["content"])

                    # --- Xử lý Input của người dùng ---
                    if prompt := st.chat_input("Hỏi về Tốc độ tăng trưởng, Tỷ trọng, hoặc các chỉ số khác..."):
                        
                        # 1. Hiển thị tin nhắn người dùng
                        st.session_state.messages.append({"role": "user", "content": prompt})
                        with st.chat_message("user"):
                            st.markdown(prompt)

                        # 2. Gửi yêu cầu đến Gemini và nhận phản hồi
                        with st.chat_message("assistant"):
                            with st.spinner("Đang phân tích câu hỏi của bạn..."):
                                # Gửi tin nhắn qua chat session để duy trì ngữ cảnh
                                response = st.session_state.chat_session.send_message(prompt)
                                st.markdown(response.text)
                        
                        # 3. Thêm phản hồi của AI vào lịch sử chat
                        st.session_state.messages.append({"role": "assistant", "content": response.text})

                except APIError as e:
                    st.error(f"Lỗi khởi tạo Chat Session: Vui lòng kiểm tra Khóa API hoặc giới hạn sử dụng. Chi tiết lỗi: {e}")
                except Exception as e:
                    st.error(f"Đã xảy ra lỗi không xác định trong quá trình Chat: {e}")

    except ValueError as ve:
        st.error(f"Lỗi cấu trúc dữ liệu: {ve}. Vui lòng kiểm tra xem bạn đã có chỉ tiêu 'TỔNG CỘNG TÀI SẢN' chưa.")
    except Exception as e:
        st.error(f"Có lỗi xảy ra khi đọc hoặc xử lý file: {e}. Vui lòng kiểm tra định dạng file và cột dữ liệu.")

else:
    st.info("Vui lòng tải lên file Excel để bắt đầu phân tích.")
