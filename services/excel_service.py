import pandas as pd
import os

def check_existing_pipeline_info(pipeline_name):
    """Check if pipeline_info.xlsx exists and get account/role mappings."""
    excel_path = "/Users/venkiraj/Documents/flask/pipeline_info.xlsx"
    
    if not os.path.exists(excel_path):
        return {}
    
    try:
        df = pd.read_excel(excel_path, sheet_name='PipelineMapping')
        
        pipeline_mappings = {}
        pipeline_data = df[df['Pipeline'] == pipeline_name]
        
        for _, row in pipeline_data.iterrows():
            key = f"{row['Region']}:{row['Account']}:{row['Environment']}"
            pipeline_mappings[key] = {
                'account': row['Account'],
                'region': row['Region'],
                'role': row['Role'],
                'environment': row['Environment']
            }
        
        return pipeline_mappings
    except Exception:
        return {}

def save_pipeline_mappings(pipeline_name, mappings):
    """Save pipeline mappings to Excel file."""
    excel_path = "/Users/venkiraj/Documents/flask/pipeline_info.xlsx"
    
    try:
        # Create DataFrame from mappings
        df_new = pd.DataFrame(mappings)
        
        if os.path.exists(excel_path):
            # Read existing data
            df_existing = pd.read_excel(excel_path, sheet_name='PipelineMapping')
            
            # Remove old entries for this pipeline
            df_existing = df_existing[df_existing['Pipeline'] != pipeline_name]
            
            # Combine with new data
            df_combined = pd.concat([df_existing, df_new], ignore_index=True)
        else:
            df_combined = df_new
        
        # Save to Excel
        with pd.ExcelWriter(excel_path, engine='openpyxl') as writer:
            df_combined.to_excel(writer, sheet_name='PipelineMapping', index=False)
        
    except Exception:
        pass

def create_stack_report(pipeline_name, stack_reports):
    """Create Excel report for stack failures."""
    if not stack_reports:
        return None
    
    try:
        df = pd.DataFrame(stack_reports)
        excel_path = f"/Users/venkiraj/Documents/flask/{pipeline_name}_stack_report.xlsx"
        
        # Create Excel writer with xlsxwriter engine for formatting
        with pd.ExcelWriter(excel_path, engine='xlsxwriter') as writer:
            df.to_excel(writer, sheet_name='Stack Report', index=False)
            
            # Get the workbook and worksheet objects
            workbook = writer.book
            worksheet = writer.sheets['Stack Report']
            
            # Set column widths
            worksheet.set_column('A:A', 25)  # pipeline
            worksheet.set_column('B:B', 30)  # stack_name
            worksheet.set_column('C:C', 15)  # status
            worksheet.set_column('D:D', 15)  # environment
            worksheet.set_column('E:E', 15)  # region
            worksheet.set_column('F:F', 15)  # account
            worksheet.set_column('G:G', 60)  # root_cause (same as before)
            worksheet.set_column('H:H', 60)  # resolution (increased to match root_cause)
        
        return excel_path
    except Exception:
        return None
