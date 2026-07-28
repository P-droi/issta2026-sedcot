#include<stdio.h>

int main(void){
    char num[4];
    scanf("%s",num);
    puts(num[0] == num[2] ? "Yes" : "No");
}