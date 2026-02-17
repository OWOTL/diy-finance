import streamlit as st
import pandas as pd
import io

st.set_page_config(layout="wide", page_title="好会计超级DIY生成器")

st.title("🛠️ 高自由度财务凭证生成器 (防崩溃版)")

# --- 1. 初始化规则数据 (如果不小心删光了，刷新页面会恢复默认) ---
if 'rules' not in st.session_state:
    # 默认给一个基础结构，你可以随便改
    st.session_state.rules = pd.DataFrame([
        {"你的业务类型": "销售收款", "借贷方向": "借", "好会计科目编码": "100201", "生成摘要模板": "收到{客户}货款", "辅助核算关联列": "客户"},
        {"你的业务类型": "销售收款", "借贷方向": "贷", "好会计科目编码": "112201", "生成摘要模板": "销货回款", "辅助核算关联列": "客户"}
    ])

# --- 侧边栏：核心配置区 (防崩溃的关键) ---
with st.sidebar:
    st.header("🔧 系统配置 (映射关系)")
    st.info("💡 无论你把右边的表格改成什么样，在这里告诉我哪一列对应什么功能，系统就不会崩！")
    
    # 获取当前规则表的所有列名
    current_columns = st.session_state.rules.columns.tolist()
    
    st.markdown("### 1. 规则表映射")
    col_biz_type = st.selectbox("哪一列是【业务类型】?", current_columns, index=0)
    col_direction = st.selectbox("哪一列是【借贷方向】?", current_columns, index=1)
    col_code = st.selectbox("哪一列是【科目编码】?", current_columns, index=2)
    col_summary = st.selectbox("哪一列是【摘要模板】?", current_columns, index=3)
    col_match = st.selectbox("哪一列是【辅助关联列】?", current_columns, index=4)

    st.divider()
    
    st.markdown("### 2. 流水表映射")
    st.caption("上传流水表后，如果列名对不上，请在这里调整")
    # 这里先定义变量，等文件上传后再让用户选
    
# --- 主界面 ---
tab1, tab2 = st.tabs(["🎨 1. DIY 规则定义", "🚀 2. 生成与导出"])

# ===============================================
# 界面 1: 高自由度规则编辑
# ===============================================
with tab1:
    st.subheader("自定义你的规则表")
    st.markdown("""
    - **修改标题**：双击表头即可改名。
    - **移动列**：鼠标按住表头左右拖动。
    - **增删列**：在表格上右键，可以增加新列（比如加个'备注'）或删除列。
    - **注意**：改完后，记得去左侧侧边栏确认映射关系是否正确。
    """)
    
    # 开启 num_rows="dynamic" 允许增删行
    # 这里的 data_editor 是全功能的，允许用户改结构
    updated_df = st.data_editor(
        st.session_state.rules,
        num_rows="dynamic",
        use_container_width=True,
        key="rule_editor"
    )
    st.session_state.rules = updated_df

# ===============================================
# 界面 2: 容错生成
# ===============================================
with tab2:
    st.subheader("上传流水并生成")
    
    uploaded_file = st.file_uploader("上传 Excel 流水文件", type=['xlsx', 'xls'])
    
    if uploaded_file:
        # 读取流水数据
        df_raw = pd.read_excel(uploaded_file).fillna("")
        raw_cols = df_raw.columns.tolist()
        
        # --- 动态流水表映射 (在有文件后显示) ---
        with st.sidebar:
            raw_col_biz = st.selectbox("流水表中，哪一列是【业务类型】?", raw_cols, index=0 if len(raw_cols)>0 else 0)
            raw_col_money = st.selectbox("流水表中，哪一列是【金额】?", raw_cols, index=1 if len(raw_cols)>1 else 0)
            
        st.write("已读取数据预览 (前3行):")
        st.dataframe(df_raw.head(3))
        
        if st.button("开始生成"):
            # --- 核心逻辑 (包裹在 try-except 中防止崩溃) ---
            try:
                results = []
                # 遍历流水表
                for idx, row in df_raw.iterrows():
                    # 获取当前行的业务类型 (通过映射获取，而不是写死列名)
                    current_biz_type = row[raw_col_biz]
                    
                    # 在规则表中寻找匹配项
                    # 使用 col_biz_type 变量，而不是 '业务类型' 字符串
                    matched_rules = st.session_state.rules[
                        st.session_state.rules[col_biz_type] == current_biz_type
                    ]
                    
                    if matched_rules.empty:
                        # 如果找不到规则，跳过或记录错误（这里选择跳过）
                        continue
                        
                    for _, rule in matched_rules.iterrows():
                        # 1. 处理摘要替换
                        raw_summary = str(rule[col_summary]) # 获取模板
                        final_summary = raw_summary
                        # 智能替换：查找 {xxx} 并替换为流水表里的对应列内容
                        for c in raw_cols:
                            if f"{{{c}}}" in final_summary:
                                final_summary = final_summary.replace(f"{{{c}}}", str(row[c]))
                        
                        # 2. 处理辅助核算
                        aux_info = ""
                        # 获取规则里配置的关联列名
                        link_col_name = rule[col_match]
                        # 如果这个列名在流水表里存在，就取值
                        if link_col_name and link_col_name in df_raw.columns:
                            aux_info = row[link_col_name]

                        # 3. 确定金额
                        money = row[raw_col_money]
                        direction = rule[col_direction] # '借' 或 '贷'
                        
                        # 4. 构建分录
                        entry = {
                            "凭证类别": "记",
                            "凭证号": idx + 1,
                            "凭证日期": row.get('日期', ''), # 日期尝试自动获取，没有这就空
                            "摘要": final_summary,
                            "科目编码": rule[col_code],
                            "科目名称": "", # 这里如果规则表里有科目名称列，你也可以映射进来
                            "借方金额": money if direction == '借' else 0,
                            "贷方金额": money if direction == '贷' else 0,
                            "辅助核算": aux_info
                        }
                        results.append(entry)
                
                # 保存结果到 Session State
                st.session_state.result_df = pd.DataFrame(results)
                st.success(f"成功生成 {len(results)} 条分录！请在下方预览。")
                
            except Exception as e:
                st.error(f"发生错误，请检查左侧的列名映射是否正确。\n错误详情: {e}")

        # --- 预览与导出 ---
        if 'result_df' in st.session_state and not st.session_state.result_df.empty:
            st.divider()
            st.subheader("最终结果微调")
            
            # 允许最后修改
            final_df = st.data_editor(
                st.session_state.result_df, 
                num_rows="dynamic",
                use_container_width=True,
                height=500
            )
            
            # 导出
            output = io.BytesIO()
            with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
                final_df.to_excel(writer, index=False)
                
            st.download_button(
                "📥 下载最终文件",
                data=output.getvalue(),
                file_name="好会计导入文件.xlsx",
                mime="application/vnd.ms-excel"
            )