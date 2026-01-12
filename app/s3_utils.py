"""
S3 Utility Functions
Handles AWS S3 operations for fetching and downloading CSV files.
"""

import os
import logging
import tempfile
from typing import List, Tuple
import boto3
from botocore.exceptions import ClientError, NoCredentialsError

logger = logging.getLogger("fintax")


def get_s3_client():
    """
    Create and return an S3 client using environment variables.
    
    Returns:
        boto3.client: Configured S3 client
        
    Raises:
        ValueError: If AWS credentials are not configured
    """
    aws_access_key = os.getenv("AWS_ACCESS_KEY_ID")
    aws_secret_key = os.getenv("AWS_SECRET_ACCESS_KEY")
    aws_region = os.getenv("AWS_REGION", "ap-south-1")
    
    if not aws_access_key or not aws_secret_key:
        raise ValueError(
            "AWS credentials not configured. Please set AWS_ACCESS_KEY_ID "
            "and AWS_SECRET_ACCESS_KEY in .env file"
        )
    
    try:
        s3_client = boto3.client(
            's3',
            aws_access_key_id=aws_access_key,
            aws_secret_access_key=aws_secret_key,
            region_name=aws_region
        )
        logger.info("✅ S3 client initialized successfully")
        return s3_client
    except Exception as e:
        logger.error(f"❌ Failed to initialize S3 client: {str(e)}")
        raise


def fetch_csvs_from_s3(
    bucket_name: str = None,
    prefix: str = None,
    temp_dir: str = None
) -> Tuple[List[str], int]:
    """
    Fetch all CSV files from S3 bucket and download to temporary location.
    
    Args:
        bucket_name: S3 bucket name (defaults to S3_BUCKET_NAME from env)
        prefix: S3 prefix/folder path (defaults to S3_CSV_PREFIX from env)
        temp_dir: Temporary directory to store files (creates one if not provided)
        
    Returns:
        Tuple[List[str], int]: List of local file paths and count of files downloaded
        
    Raises:
        ValueError: If bucket configuration is missing
        ClientError: If S3 operation fails
    """
    # Get configuration from environment
    bucket_name = bucket_name or os.getenv("S3_BUCKET_NAME")
    prefix = prefix or os.getenv("S3_CSV_PREFIX", "")
    
    if not bucket_name:
        raise ValueError(
            "S3 bucket not configured. Please set S3_BUCKET_NAME in .env file"
        )
    
    # Create temporary directory if not provided
    if temp_dir is None:
        temp_dir = tempfile.mkdtemp(prefix="s3_csvs_")
    
    os.makedirs(temp_dir, exist_ok=True)
    
    logger.info(f"📂 Fetching CSV files from S3: s3://{bucket_name}/{prefix}")
    
    try:
        s3_client = get_s3_client()
        
        # List objects in the bucket with the given prefix
        response = s3_client.list_objects_v2(
            Bucket=bucket_name,
            Prefix=prefix
        )
        
        if 'Contents' not in response:
            logger.warning(f"⚠️ No files found in s3://{bucket_name}/{prefix}")
            return [], 0
        
        csv_files = []
        downloaded_count = 0
        
        for obj in response['Contents']:
            key = obj['Key']
            
            # Skip if it's a directory or not a CSV file
            if key.endswith('/') or not key.lower().endswith('.csv'):
                continue
            
            # Extract filename from the key
            filename = os.path.basename(key)
            local_path = os.path.join(temp_dir, filename)
            
            # Download the file
            logger.info(f"⬇️ Downloading: {key}")
            s3_client.download_file(bucket_name, key, local_path)
            
            csv_files.append(local_path)
            downloaded_count += 1
            logger.info(f"✅ Downloaded: {filename}")
        
        logger.info(f"✅ Total CSV files downloaded: {downloaded_count}")
        return csv_files, downloaded_count
        
    except NoCredentialsError:
        logger.error("❌ AWS credentials not found or invalid")
        raise ValueError("AWS credentials not found or invalid")
    except ClientError as e:
        error_code = e.response['Error']['Code']
        error_msg = e.response['Error']['Message']
        logger.error(f"❌ S3 Error [{error_code}]: {error_msg}")
        raise
    except Exception as e:
        logger.error(f"❌ Unexpected error fetching from S3: {str(e)}")
        raise


def cleanup_temp_files(file_paths: List[str]):
    """
    Clean up temporary files and their parent directory.
    
    Args:
        file_paths: List of file paths to clean up
    """
    if not file_paths:
        return
    
    try:
        # Get parent directory from first file
        if file_paths:
            temp_dir = os.path.dirname(file_paths[0])
            
            # Remove all files
            for file_path in file_paths:
                if os.path.exists(file_path):
                    os.remove(file_path)
                    logger.debug(f"🗑️ Cleaned up: {file_path}")
            
            # Remove directory if empty
            if os.path.exists(temp_dir) and not os.listdir(temp_dir):
                os.rmdir(temp_dir)
                logger.debug(f"🗑️ Removed temp directory: {temp_dir}")
                
    except Exception as e:
        logger.warning(f"⚠️ Cleanup warning: {str(e)}")
