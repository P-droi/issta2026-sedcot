#include <stdio.h>
#include <string.h>
int main(void){
    // Your code here!
    char s[100000];
    int n, m, i;
    
    scanf("%d",&n);
    scanf("%s",s);
    
    m=strlen(s);
    for(i=0;i<m;i++) s[i]='A'+(s[i]-'A'+n)%26;
    
    printf("%s",s);
    return 0;
}